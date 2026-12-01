/**
 * Предпросмотр карты шутера от первого лица.
 *
 * Загружает web/assets/shooter-map.glb (glTF 2.0, Draco) и берёт набор
 * AABB-коллайдеров из web/assets/shooter-map.collision.json, который собирается
 * в Blender (tools/build_shooter_map.py). Это техническая проверка карты и
 * основа контроллера для будущего шутера.
 *
 * Система координат glTF: X — восток, Y — высота, Z — юг (в Blender +Y — север).
 */
import * as THREE from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { DRACOLoader } from "three/addons/loaders/DRACOLoader.js";

const canvas = document.querySelector("#shooter-canvas");
const loading = document.querySelector("#shooter-loading");
const positionLabel = document.querySelector("#shooter-position");
const zoneLabel = document.querySelector("#shooter-zone");
const colliderLabel = document.querySelector("#shooter-colliders");

const scene = new THREE.Scene();
scene.background = new THREE.Color(0x9fb6c9);
scene.fog = new THREE.Fog(0x9fb6c9, 95, 280);

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.05;

const camera = new THREE.PerspectiveCamera(78, 1, 0.05, 300);
camera.position.set(0, 1.62, 28);

scene.add(new THREE.HemisphereLight(0xdce9f5, 0x4a4640, 0.75));
const sun = new THREE.DirectionalLight(0xfff1d8, 1.7);
sun.position.set(-40, 60, 30);
scene.add(sun);

// ---------------------------------------------------------------------------
// состояние игрока
// ---------------------------------------------------------------------------
const PLAYER = {
  radius: 0.38,
  height: 1.78,
  eye: 1.62,
  speed: 5.4,
  sprint: 8.6,
  jump: 6.4,
  gravity: 19.0,
};

const player = {
  position: new THREE.Vector3(0, 0, 28),
  velocity: new THREE.Vector3(),
  yaw: Math.PI,
  pitch: 0,
  grounded: false,
};

const keys = new Set();
const colliders = [];
const spawns = [];
const debugBoxes = new THREE.Group();
debugBoxes.visible = false;
scene.add(debugBoxes);

const GROUND_Y = 0;
const MAP_BOUNDS = { x: [-51, 51], z: [-51, 51] };

// Зоны описаны в координатах карты (север = -Z в glTF).
const ZONES = [
  { name: "Главный цех", test: (x, z) => x > -20 && x < 16 && z > -16 && z < 12 },
  { name: "Склад (запад)", test: (x, z) => x > -46 && x < -28 && z > -34 && z < -10 },
  { name: "Танковый парк", test: (x, z) => x > 26 && x < 47 && z > -26 && z < 0 },
  { name: "Логистика", test: (x, z) => x > 24 && x < 44 && z > 14 && z < 30 },
  { name: "Насосная", test: (x, z) => x > -44 && x < -28 && z > 16 && z < 30 },
  { name: "Офис", test: (x, z) => x > 28 && x < 44 && z > -44 && z < -28 },
  { name: "Силосы", test: (x, z) => x > -46 && x < -28 && z > -46 && z < -34 },
  { name: "Площадка (юг)", test: (x, z) => x > -24 && x < 20 && z > 18 && z < 46 },
];

function zoneName(x, z) {
  for (const zone of ZONES) {
    if (zone.test(x, z)) return zone.name;
  }
  return "Периметр";
}

// ---------------------------------------------------------------------------
// загрузка карты и коллизий
// ---------------------------------------------------------------------------
const draco = new DRACOLoader();
draco.setDecoderPath("https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/libs/draco/");

const loader = new GLTFLoader();
loader.setDRACOLoader(draco);

async function loadMap() {
  const [gltf, collision] = await Promise.all([
    new Promise((resolve, reject) => loader.load("/assets/shooter-map.glb?v=map-2", resolve, undefined, reject)),
    fetch("/assets/shooter-map.collision.json?v=map-2").then((response) => response.json()),
  ]);

  scene.add(gltf.scene);

  // лампы из Blender приходят в ваттах, а Three.js ждёт канделы
  gltf.scene.traverse((object) => {
    if (!object.isLight) return;
    object.intensity = 14;
    object.distance = 24;
    object.decay = 1.7;
  });

  for (const entry of collision.boxes) {
    const min = new THREE.Vector3(...entry.min);
    const max = new THREE.Vector3(...entry.max);
    colliders.push({ min, max, kind: entry.kind, name: entry.name });
  }
  for (const spawn of collision.spawns) {
    spawns.push(new THREE.Vector3(spawn.x, spawn.y, spawn.z));
  }
  if (collision.ground) {
    MAP_BOUNDS.x = collision.ground.bounds.x;
    MAP_BOUNDS.z = collision.ground.bounds.z;
  }

  colliderLabel.textContent = String(colliders.length);
  loading.hidden = true;
  if (spawns.length) respawn(spawns[0]);
  // хук для отладки и будущей игры
  window.shooterPreview = { player, colliders, spawns, respawn, scene, camera, renderer };
  window.addEventListener("keydown", onKeyDown, { passive: false });
  renderer.setAnimationLoop(render);
}

loadMap().catch((error) => {
  loading.textContent = `Не удалось загрузить карту: ${error.message}`;
  console.error("Shooter map load failed", error);
});

function addDebugBox(collider) {
  const size = collider.max.clone().sub(collider.min);
  const mesh = new THREE.Mesh(
    new THREE.BoxGeometry(size.x, size.y, size.z),
    new THREE.MeshBasicMaterial({ color: 0x35e08a, wireframe: true, transparent: true, opacity: 0.3 })
  );
  mesh.position.copy(collider.min).add(collider.max).multiplyScalar(0.5);
  debugBoxes.add(mesh);
}

// ---------------------------------------------------------------------------
// управление
// ---------------------------------------------------------------------------
function onKeyDown(event) {
  if (["KeyW", "KeyA", "KeyS", "KeyD", "Space", "ShiftLeft", "ShiftRight"].includes(event.code)) {
    event.preventDefault();
  }
  keys.add(event.code);
  if (event.code === "KeyG") {
    debugBoxes.visible = !debugBoxes.visible;
    if (debugBoxes.visible) colliders.forEach(addDebugBox);
  }
  if (event.code === "KeyR") {
    respawn();
  }
}

function respawn(point) {
  const target = point || (spawns.length ? spawns[Math.floor(Math.random() * spawns.length)] : null);
  if (target) {
    player.position.set(target.x, target.y + 0.05, target.z);
    // смотрим в сторону центра карты
    const dx = -target.x;
    const dz = -target.z;
    player.yaw = Math.atan2(-dx, -dz);
  }
  player.velocity.set(0, 0, 0);
  player.pitch = 0;
}

window.addEventListener("keyup", (event) => keys.delete(event.code));
window.addEventListener("blur", () => keys.clear());

canvas.addEventListener("click", () => canvas.requestPointerLock());
document.addEventListener("mousemove", (event) => {
  if (document.pointerLockElement !== canvas) return;
  player.yaw -= event.movementX * 0.0022;
  player.pitch -= event.movementY * 0.0022;
  player.pitch = Math.max(-1.5, Math.min(1.5, player.pitch));
});

// ---------------------------------------------------------------------------
// столкновения (AABB)
// ---------------------------------------------------------------------------
function overlaps(collider) {
  const { radius, height } = PLAYER;
  const position = player.position;
  return (
    position.x + radius > collider.min.x &&
    position.x - radius < collider.max.x &&
    position.z + radius > collider.min.z &&
    position.z - radius < collider.max.z &&
    position.y + height > collider.min.y + 0.02 &&
    position.y < collider.max.y - 0.02
  );
}

function resolveAxis(axis) {
  for (const collider of colliders) {
    if (!overlaps(collider)) continue;
    if (axis === "y") {
      const centre = (collider.min.y + collider.max.y) / 2;
      if (player.position.y < centre) {
        player.position.y = collider.min.y - PLAYER.height;
        if (player.velocity.y > 0) player.velocity.y = 0;
      } else {
        player.position.y = collider.max.y;
        if (player.velocity.y <= 0) {
          player.velocity.y = 0;
          player.grounded = true;
        }
      }
    } else if (axis === "x") {
      const centre = (collider.min.x + collider.max.x) / 2;
      player.position.x = player.position.x < centre
        ? collider.min.x - PLAYER.radius
        : collider.max.x + PLAYER.radius;
      player.velocity.x = 0;
    } else {
      const centre = (collider.min.z + collider.max.z) / 2;
      player.position.z = player.position.z < centre
        ? collider.min.z - PLAYER.radius
        : collider.max.z + PLAYER.radius;
      player.velocity.z = 0;
    }
  }
}

// ---------------------------------------------------------------------------
// основной цикл
// ---------------------------------------------------------------------------
const forward = new THREE.Vector3();
const right = new THREE.Vector3();
const wish = new THREE.Vector3();
let last = performance.now();

function render() {
  const now = performance.now();
  const delta = Math.min(0.05, (now - last) / 1000);
  last = now;

  const sprinting = keys.has("ShiftLeft") || keys.has("ShiftRight");
  const speed = sprinting ? PLAYER.sprint : PLAYER.speed;

  forward.set(-Math.sin(player.yaw), 0, -Math.cos(player.yaw));
  right.set(Math.cos(player.yaw), 0, -Math.sin(player.yaw));
  wish.set(0, 0, 0);
  if (keys.has("KeyW")) wish.add(forward);
  if (keys.has("KeyS")) wish.sub(forward);
  if (keys.has("KeyD")) wish.add(right);
  if (keys.has("KeyA")) wish.sub(right);
  if (wish.lengthSq() > 0) wish.normalize().multiplyScalar(speed);

  player.velocity.x = wish.x;
  player.velocity.z = wish.z;
  player.velocity.y -= PLAYER.gravity * delta;
  if (player.grounded && keys.has("Space")) {
    player.velocity.y = PLAYER.jump;
    player.grounded = false;
  }

  player.grounded = false;
  player.position.addScaledVector(player.velocity, delta);
  resolveAxis("x");
  resolveAxis("z");
  resolveAxis("y");

  if (player.position.y <= GROUND_Y) {
    player.position.y = GROUND_Y;
    if (player.velocity.y < 0) player.velocity.y = 0;
    player.grounded = true;
  }
  player.position.x = Math.max(MAP_BOUNDS.x[0], Math.min(MAP_BOUNDS.x[1], player.position.x));
  player.position.z = Math.max(MAP_BOUNDS.z[0], Math.min(MAP_BOUNDS.z[1], player.position.z));

  camera.position.set(player.position.x, player.position.y + PLAYER.eye, player.position.z);
  camera.rotation.set(player.pitch, player.yaw, 0, "YXZ");

  positionLabel.textContent =
    `${player.position.x.toFixed(1)} / ${player.position.y.toFixed(1)} / ${player.position.z.toFixed(1)}`;
  zoneLabel.textContent = zoneName(player.position.x, player.position.z);

  renderer.render(scene, camera);
}

function resize() {
  const width = window.innerWidth;
  const height = window.innerHeight;
  if (!width || !height) return;
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}
window.addEventListener("resize", resize);
resize();
