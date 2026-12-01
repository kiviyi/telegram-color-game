import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";
import { GLTFLoader } from "https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js";

const canvas = document.querySelector("#race-canvas");
const viewport = document.querySelector(".race-viewport");
const loading = document.querySelector("#race-loading");
const message = document.querySelector("#race-message");
const lapLabel = document.querySelector("#race-lap");
const timeLabel = document.querySelector("#race-time");
const bestLabel = document.querySelector("#race-best");
const speedLabel = document.querySelector("#race-speed");
const roomInfo = document.querySelector("#race-room-info");
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x28623f);

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.35));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.2;

const camera = new THREE.PerspectiveCamera(52, 1, 0.1, 180);
camera.up.set(0, 1, 0);
scene.add(new THREE.HemisphereLight(0xe5f5dc, 0x26382c, 2.2));
const sun = new THREE.DirectionalLight(0xffedcd, 3.1);
sun.position.set(-12, -10, 28);
scene.add(sun);

let track = null;
let playerCar = null;
let cars = [];
let raceRoom = null;
let raceToken = null;
let raceLaps = 3;
let localPlayer = null;
let lastStateSent = 0;
let raceFinished = false;
let localFinishSent = false;
let pendingRaceSession = null;
let active = false;
let running = false;
let elapsed = 0;
let speed = 0;
let heading = 0;
let lap = 1;
let routeDistance = 0;
let lateralOffset = 0;
let lastTime = 0;
let frame = 0;
const controls = { left: false, right: false, accelerate: false, brake: false };
let lateralSpeed = 0;
const route = [[-31,-40],[-15,-40],[5,-40],[28,-40],[45,-38],[55,-30],[59,-20],[55,-9],[46,-3],[38,1],[34,9],[36,16],[43,21],[53,25],[60,33],[60,43],[53,50],[42,53],[30,52],[21,47],[14,39],[8,31],[-1,29],[-12,33],[-21,43],[-31,50],[-43,51],[-53,45],[-59,36],[-59,25],[-53,16],[-43,10],[-35,4],[-33,-4],[-38,-11],[-47,-16],[-57,-23],[-61,-32],[-57,-39],[-48,-40]];
const routeMetrics = (() => {
  const segments = [];
  let total = 0;
  for (let i = 0; i < route.length; i++) {
    const a = route[i], b = route[(i + 1) % route.length];
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    segments.push({ start: total, length, a, b });
    total += length;
  }
  return { segments, length: total };
})();
const carDimensions = { halfWidth: 1.1, halfLength: 2.0 };
const carColors = [0x1689ed, 0xf47b20, 0x8c4de8, 0x39b978, 0xe34665, 0xe8bc32, 0x38c9c4, 0xb9d6e8];

const storedBest = Number(localStorage.getItem("race-best-ms")) || 0;
bestLabel.textContent = storedBest ? formatTime(storedBest) : "--:--.--";

function makeCar(config) {
  const group = new THREE.Group();
  const prefix = config.prefix;
  const findPart = (partName) => {
    const expected = `${prefix} ${partName}`;
    let match = null;
    track.traverse((object) => {
      const normalize = (value) => value.toLowerCase().replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
      const name = normalize(object.name);
      const target = normalize(expected);
      const geometryName = object.geometry?.name?.toLowerCase() || "";
      if (!match && (name === target || name.startsWith(`${target} `) || name.startsWith(`${target}.`) || name.includes(target) || geometryName.includes(target))) {
        match = object;
      }
    });
    return match;
  };
  const body = findPart("body");
  if (!body) {
    const available = [];
    track.traverse((object) => available.push(`${object.name} [${object.geometry?.name || ""}]`));
    throw new Error(`Model part not found: ${prefix} body; available: ${available.filter((name) => name.toLowerCase().includes("azure") || name.toLowerCase().includes("racer")).slice(0, 12).join(", ")}`);
  }
  track.updateMatrixWorld(true);
  const bodyBox = new THREE.Box3().setFromObject(body);
  const pivot = new THREE.Vector3(bodyBox.min.x, bodyBox.getCenter(new THREE.Vector3()).y, bodyBox.max.z);
  const parts = [];
  track.traverse((source) => parts.push(source));
  for (const source of parts) {
    const normalize = (value) => value.toLowerCase().replace(/[_-]+/g, " ").replace(/\s+/g, " ").trim();
    const sourceName = normalize(`${source.name} ${source.geometry?.name || ""}`);
    if (!sourceName.includes(normalize(prefix))) continue;
    if (sourceName.includes("wheel") || sourceName.includes("rim")) continue;
    if (!source.isMesh && !source.children.some((child) => child.isMesh)) continue;
    if (!source.isMesh) continue;
    const part = source.clone(true);
    part.traverse((child) => { child.visible = true; });
    part.matrixAutoUpdate = false;
    part.matrix.copy(new THREE.Matrix4().makeTranslation(-pivot.x, -pivot.y, -pivot.z).multiply(source.matrixWorld));
     if (part.material && (sourceName.includes("body") || sourceName.includes("wing") || sourceName.includes("splitter"))) {
       const tinted = Array.isArray(part.material) ? part.material.map((material) => material.clone()) : part.material.clone();
       for (const material of (Array.isArray(tinted) ? tinted : [tinted])) if (material.color) material.color.setHex(config.color);
       part.material = tinted;
     }
    group.add(part);
  }
  const wheels = [];
  const steerPivots = [];
  for (const axle of ["rear", "front"]) for (const side of ["L", "R"]) {
    const steeringPivot = new THREE.Group();
    const sourceWheel = findPart(`${axle} wheel ${side}`);
    const sourceRim = findPart(`${axle} rim ${side}`);
    if (!sourceWheel || !sourceRim) throw new Error(`Wheel model not found: ${prefix} ${axle} ${side}`);
    const wheelWorld = sourceWheel.getWorldPosition(new THREE.Vector3());
    const wheelPosition = wheelWorld.clone().sub(pivot);
    wheelPosition.z = wheelWorld.z - pivot.z;
    steeringPivot.position.copy(wheelPosition);
    const wheelGroup = new THREE.Group();
    const wheel = sourceWheel.clone(true);
    wheel.traverse((child) => { child.visible = true; });
    wheel.position.set(0, 0, 0);
    wheel.quaternion.copy(new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().extractRotation(sourceWheel.matrixWorld)));
    wheel.scale.copy(sourceWheel.getWorldScale(new THREE.Vector3()));
    wheel.matrixAutoUpdate = true;
    wheelGroup.add(wheel);
    const rim = sourceRim.clone(true);
    rim.traverse((child) => { child.visible = true; });
    rim.position.set(0, 0, 0);
    rim.quaternion.copy(new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().extractRotation(sourceRim.matrixWorld)));
    rim.scale.copy(sourceRim.getWorldScale(new THREE.Vector3()));
    wheelGroup.add(rim);
    steeringPivot.add(wheelGroup);
    group.add(steeringPivot);
    wheels.push(wheelGroup);
    if (axle === "front") steerPivots.push(steeringPivot);
  }
  group.userData.wheels = wheels;
  group.userData.steeredWheels = steerPivots;
  group.userData.speed = 0;
  group.userData.lateralSpeed = 0;
  group.userData.heading = 0;
  group.userData.steering = 0;
  group.userData.prefix = prefix;
  group.name = prefix;
  return group;
}

new GLTFLoader().load("/assets/race-track.glb?v=car-models-5", (gltf) => {
  track = gltf.scene;
  track.rotation.x = Math.PI / 2;
  scene.add(track);
  track.updateMatrixWorld(true);
  if (pendingRaceSession) setRaceSession(pendingRaceSession);
  track.traverse((object) => {
    if (object.name.toLowerCase().includes("racer")) object.visible = false;
  });
  loading.hidden = true;
  resize();
}, undefined, (error) => {
  loading.textContent = `Не удалось загрузить трассу: ${error.message}`;
  console.error("Race asset load failed", error);
});

function resize() {
  const width = viewport.clientWidth;
  const height = viewport.clientHeight;
  if (!width || !height) return;
  renderer.setSize(width, height, false);
  camera.aspect = width / height;
  camera.updateProjectionMatrix();
}
new ResizeObserver(resize).observe(viewport);

function resetRace(startImmediately = false) {
  if (!playerCar) return;
  speed = 0;
  heading = Math.atan2(route[1][1] - route[0][1], route[1][0] - route[0][0]);
  lap = 1;
  routeDistance = 0;
  lateralOffset = ((localPlayer?.number || 1) - 1) * 2.4;
  lateralSpeed = 0;
  elapsed = 0;
  running = startImmediately;
  raceFinished = false;
  localFinishSent = false;
  message.hidden = true;
  message.textContent = "";
  playerCar.position.set(route[0][0], route[0][1] + lateralOffset, 0.7);
  playerCar.rotation.set(0, 0, heading - Math.PI / 2);
  playerCar.userData.speed = 0;
  playerCar.userData.lateralSpeed = 0;
  playerCar.userData.heading = heading;
  playerCar.userData.steering = 0;
  updateHud();
}

function setRaceSession({ room, token }) {
  if (!track) {
    pendingRaceSession = { room, token };
    return;
  }
  pendingRaceSession = null;
  const previousRoom = raceRoom;
  const previousRoster = previousRoom?.players.map((player) => player.token).join(":");
  raceRoom = room;
  raceToken = token;
  raceLaps = room.laps;
  const current = room.players.find((player) => player.token === token);
  if (!current) return;
  const roster = room.players.map((player) => player.token).join(":");
  const rosterChanged = roster !== previousRoster;
  if (!playerCar || localPlayer?.token !== token || rosterChanged) {
    cars.forEach((car) => scene.remove(car));
    cars = room.players.map((player, index) => makeCar({
      prefix: index % 2 ? "Tangerine racer" : "Azure racer",
      color: carColors[index % carColors.length],
    }));
    cars.forEach((car) => scene.add(car));
    playerCar = cars[room.players.findIndex((player) => player.token === token)];
    localPlayer = current;
    resetRace(room.started);
  }
  localPlayer = current;
  if (!rosterChanged && room.started && (!previousRoom?.started || room.round !== previousRoom.round)) resetRace(true);
  if (!room.started) running = false;
  raceLaps = room.laps;
  active = true;
  resize();
  updateRaceRoom(room, token);
}
function updateRaceRoom(room, token) {
  const me = room.players.find((player) => player.token === token);
  if (!me) return;
  const finishedCount = room.players.filter((player) => player.finished).length;
  roomInfo.hidden = false;
  roomInfo.textContent = `Комната ${room.code} · ${room.players.length}/${room.maxPlayers} · кругов ${room.laps}`;
  document.querySelector("#race-lap").textContent = `${Math.min(lap, raceLaps)} / ${raceLaps}`;
  const otherPlayers = room.players.filter((player) => player.token !== token);
  otherPlayers.forEach((remote) => {
    const car = cars[remote.number - 1];
    if (!car) return;
     car.position.set(remote.x, remote.y, 0.7);
     car.rotation.z = remote.heading - Math.PI / 2;
     car.userData.speed = remote.speed;
     car.userData.heading = remote.heading;
     car.userData.steering = remote.steering || 0;
     car.userData.steeredWheels.forEach((pivot) => { pivot.rotation.z = -car.userData.steering * 0.38; });
  });
  if (room.closed) {
    running = false;
    message.innerHTML = `<strong>Участник вышел из комнаты</strong><p>Создайте новую комнату для продолжения гонки.</p><button type="button" data-race-action="exit">Выйти</button>`;
    message.hidden = false;
  } else if (!room.started) {
    running = false;
    message.innerHTML = `<strong>${room.players.length}/${room.maxPlayers} участников</strong><p>Код комнаты: <b>${room.code}</b></p><p>Ожидаем подключения игроков…</p><button type="button" data-race-action="exit">Выйти</button>`;
    message.hidden = false;
    roomInfo.textContent += ` · ожидаем ${room.maxPlayers - room.players.length}`;
  } else if (room.finished) {
    running = false;
    raceFinished = true;
    const ready = Boolean(me.ready);
    message.innerHTML = `<strong>Заезд завершён</strong><p>Готовы продолжить: ${room.readyPlayers}/${room.players.length}</p><p>${ready ? "Вы готовы — ждём остальных участников." : "Все участники завершили гонку."}</p><div class="race-result-actions"><button type="button" data-race-action="continue" ${ready ? "disabled" : ""}>${ready ? "Ждём участников…" : "Продолжить"}</button><button type="button" data-race-action="exit">Выйти</button></div>`;
    message.hidden = false;
  } else {
    if (!me.finished) message.hidden = true;
    roomInfo.textContent += ` · финишировали ${finishedCount}/${room.players.length}`;
  }
  if (room.started && !room.finished && me.finished) {
    running = false;
    message.innerHTML = `<strong>Финиш!</strong><p>Время: ${formatTime(me.elapsed || elapsed)}</p><p>Ожидаем остальных: ${finishedCount}/${room.players.length}</p><button type="button" data-race-action="exit">Выйти</button>`;
    message.hidden = false;
  }
  if (room.started && !me.finished && !room.finished) {
    for (const remote of otherPlayers) {
      const car = cars[remote.number - 1];
      if (car && remote.finished) car.userData.speed = 0;
    }
  }
}
function leaveRace() {
  active = false;
  running = false;
  clearControls();
}
window.addEventListener("race:leave", leaveRace);
window.addEventListener("race:join", (event) => setRaceSession(event.detail));
window.addEventListener("race:room-update", (event) => setRaceSession(event.detail));

function setControl(name, value) { controls[name] = value; }
function clearControls() { Object.keys(controls).forEach((key) => { controls[key] = false; }); }
document.addEventListener("keydown", (event) => {
  const key = event.key.toLowerCase();
  const map = { arrowleft: "left", a: "left", arrowright: "right", d: "right", arrowup: "accelerate", w: "accelerate", arrowdown: "brake", s: "brake", " ": "brake" };
  if (map[key]) { event.preventDefault(); setControl(map[key], true); }
});
document.addEventListener("keyup", (event) => {
  const key = event.key.toLowerCase();
  const map = { arrowleft: "left", a: "left", arrowright: "right", d: "right", arrowup: "accelerate", w: "accelerate", arrowdown: "brake", s: "brake", " ": "brake" };
  if (map[key]) setControl(map[key], false);
});
document.querySelectorAll("[data-control]").forEach((button) => {
  const control = button.dataset.control;
  button.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    setControl(control, true);
    try { button.setPointerCapture(event.pointerId); } catch { /* synthetic or unsupported pointer capture */ }
  });
  for (const eventName of ["pointerup", "pointercancel", "lostpointercapture"]) button.addEventListener(eventName, () => setControl(control, false));
});
window.addEventListener("blur", clearControls);
document.addEventListener("visibilitychange", () => { if (document.hidden) clearControls(); });

function normalizeAngle(angle) { while (angle > Math.PI) angle -= Math.PI * 2; while (angle < -Math.PI) angle += Math.PI * 2; return angle; }
function routePoint(distance) {
  const d = ((distance % routeMetrics.length) + routeMetrics.length) % routeMetrics.length;
  let low = 0, high = routeMetrics.segments.length - 1;
  while (low < high) {
    const middle = (low + high) >> 1;
    const segment = routeMetrics.segments[middle];
    if (d >= segment.start + segment.length) low = middle + 1;
    else high = middle;
  }
  const segment = routeMetrics.segments[low];
  const t = (d - segment.start) / segment.length;
  const x = THREE.MathUtils.lerp(segment.a[0], segment.b[0], t);
  const y = THREE.MathUtils.lerp(segment.a[1], segment.b[1], t);
  const dx = (segment.b[0] - segment.a[0]) / segment.length;
  const dy = (segment.b[1] - segment.a[1]) / segment.length;
  return { x, y, dx, dy, angle: Math.atan2(dy, dx) };
}
function resolveTrackCollision(distance, offset) {
  if (Math.abs(offset) <= 6.7) return offset;
  const samples = [-carDimensions.halfLength, 0, carDimensions.halfLength];
  let corrected = offset;
  for (const sample of samples) {
    const p = routePoint(distance + sample);
    const q = routePoint(distance + sample + 0.75);
    const tangentX = q.x - p.x;
    const tangentY = q.y - p.y;
    const length = Math.hypot(tangentX, tangentY) || 1;
    const nx = -tangentY / length;
    const ny = tangentX / length;
    const x = p.x + nx * corrected;
    const y = p.y + ny * corrected;
    if (distanceFromRoute(x, y) > 7.0) corrected = THREE.MathUtils.clamp(corrected, -6.7, 6.7);
  }
  return corrected;
}
function nearestRoutePoint(x, y) {
  let nearest = { distance: Infinity, routeDistance: 0 };
  for (const segment of routeMetrics.segments) {
    const dx = segment.b[0] - segment.a[0];
    const dy = segment.b[1] - segment.a[1];
    const t = THREE.MathUtils.clamp(((x - segment.a[0]) * dx + (y - segment.a[1]) * dy) / (segment.length * segment.length), 0, 1);
    const px = segment.a[0] + dx * t;
    const py = segment.a[1] + dy * t;
    const distance = Math.hypot(x - px, y - py);
    if (distance < nearest.distance) nearest = { distance, routeDistance: segment.start + segment.length * t };
  }
  return nearest;
}
function distanceFromRoute(x, y) {
  let nearestDistanceSquared = Infinity;
  for (const segment of routeMetrics.segments) {
    const dx = segment.b[0] - segment.a[0];
    const dy = segment.b[1] - segment.a[1];
    const t = THREE.MathUtils.clamp(((x - segment.a[0]) * dx + (y - segment.a[1]) * dy) / (segment.length * segment.length), 0, 1);
    const offsetX = x - (segment.a[0] + dx * t);
    const offsetY = y - (segment.a[1] + dy * t);
    nearestDistanceSquared = Math.min(nearestDistanceSquared, offsetX * offsetX + offsetY * offsetY);
  }
  return Math.sqrt(nearestDistanceSquared);
}
function carCollision(a, b) {
  const dx = a.position.x - b.position.x;
  const dy = a.position.y - b.position.y;
  const axes = [];
  for (const car of [a, b]) {
    const angle = car.userData.heading || 0;
    const forward = new THREE.Vector2(Math.cos(angle), Math.sin(angle));
    axes.push(forward, new THREE.Vector2(-forward.y, forward.x));
  }
  let smallestOverlap = Infinity;
  let collisionNormal = null;
  for (const axis of axes) {
    const forwardA = Math.abs(axis.dot(axes[0]));
    const sideA = Math.abs(axis.dot(axes[1]));
    const forwardB = Math.abs(axis.dot(axes[2]));
    const sideB = Math.abs(axis.dot(axes[3]));
    const radiusA = carDimensions.halfLength * forwardA + carDimensions.halfWidth * sideA;
    const radiusB = carDimensions.halfLength * forwardB + carDimensions.halfWidth * sideB;
    const signedDistance = dx * axis.x + dy * axis.y;
    const overlap = radiusA + radiusB - Math.abs(signedDistance);
    if (overlap <= 0) return false;
    if (overlap < smallestOverlap) {
      smallestOverlap = overlap;
      collisionNormal = axis.clone().multiplyScalar(signedDistance < 0 ? -1 : 1);
    }
  }
  const separation = smallestOverlap * 0.5 + 0.001;
  a.position.addScaledVector(collisionNormal, separation);
  b.position.addScaledVector(collisionNormal, -separation);
  const speedA = a.userData.speed;
  const speedB = b.userData.speed;
  // Keep both cars moving after contact, but remove most of their closing speed.
  const closingSpeed = speedA - speedB;
  a.userData.speed = Math.max(0, speedA - closingSpeed * 0.45);
  b.userData.speed = Math.max(0, speedB + closingSpeed * 0.45);
  return true;
}
function formatTime(ms) {
  const minutes = Math.floor(ms / 60000);
  const seconds = Math.floor(ms / 1000) % 60;
  const centiseconds = Math.floor(ms % 1000 / 10);
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}.${String(centiseconds).padStart(2, "0")}`;
}
function updateHud() {
  lapLabel.textContent = `${Math.min(lap, raceLaps)} / ${raceLaps}`;
  timeLabel.textContent = formatTime(elapsed);
  speedLabel.textContent = String(Math.round(speed * 10));
}
function finishRace() {
  running = false;
  raceFinished = true;
  const oldBest = Number(localStorage.getItem("race-best-ms")) || 0;
  if (!oldBest || elapsed < oldBest) {
    localStorage.setItem("race-best-ms", String(Math.round(elapsed)));
    bestLabel.textContent = formatTime(elapsed);
  }
  message.innerHTML = `ФИНИШ<br><span>${formatTime(elapsed)}</span>`;
  message.hidden = false;
  if (raceRoom && raceToken && !localFinishSent) {
    localFinishSent = true;
    fetch(`/api/races/${encodeURIComponent(raceRoom.code)}/state`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ playerToken: raceToken, position: routeDistance, x: playerCar.position.x, y: playerCar.position.y, heading, speed: 0, steering: 0, finished: true, elapsed }),
    }).catch(() => {});
  }
}

function tick(now) {
  requestAnimationFrame(tick);
  const dt = Math.min((now - (lastTime || now)) / 1000, 0.04);
  lastTime = now;
  if (!track || !playerCar) return;
  if (active && running && raceRoom?.started && !localPlayer?.finished) {
    elapsed += dt * 1000;
    const accelerating = controls.accelerate ? 1 : 0;
    const braking = controls.brake ? 1 : 0;
    const car = playerCar.userData;
    car.speed += (accelerating * 13 - braking * 23 - (accelerating || braking ? 0 : 3.4)) * dt;
    car.speed = THREE.MathUtils.clamp(car.speed, 0, 23);
    const steering = Number(controls.right) - Number(controls.left);
    car.steering = THREE.MathUtils.damp(car.steering, steering, 9, dt);
    car.heading = heading;
     const previousRouteDistance = routeDistance;
     routeDistance = Math.max(0, routeDistance + car.speed * dt);
    lateralSpeed += car.steering * Math.abs(car.speed) * 0.2 * dt;
    lateralSpeed *= Math.exp(-dt * (controls.brake ? 2.0 : 0.75));
    lateralOffset += lateralSpeed * dt;
    const point = routePoint(routeDistance);
    let headingError = normalizeAngle(car.heading - point.angle);
    headingError += car.steering * (0.65 + Math.abs(car.speed) / 17) * dt;
    headingError *= Math.exp(-dt * (0.55 + Math.abs(car.speed) * 0.045));
    heading = point.angle + headingError;
    car.heading = heading;
    const roadX = -point.dy, roadY = point.dx;
    playerCar.position.set(point.x + roadX * lateralOffset, point.y + roadY * lateralOffset, 0.7);
    playerCar.rotation.z = point.angle + headingError - Math.PI / 2;
    const correctedOffset = resolveTrackCollision(routeDistance, lateralOffset);
    if (correctedOffset !== lateralOffset) {
      lateralOffset = correctedOffset;
      lateralSpeed *= -0.22;
      car.speed *= Math.exp(-dt * 2.8);
    }
    if (Math.abs(lateralOffset) > 6.6) {
      lateralOffset = Math.sign(lateralOffset) * 6.6;
      lateralSpeed *= -0.22;
      car.speed *= Math.exp(-dt * 2.8);
    }
    car.lateralSpeed = lateralSpeed;
    speed = Math.max(0, Math.abs(car.speed) - Math.abs(lateralSpeed) * 0.2);
    playerCar.userData.wheels.forEach((wheel) => { wheel.rotation.x += car.speed * dt / 0.4; });
    playerCar.userData.steeredWheels.forEach((pivot) => { pivot.rotation.z = -car.steering * 0.38; });

     // A lap is completed only when forward progress crosses the actual start
     // line. This avoids false laps caused by touching an intermediate segment.
     const previousLap = Math.floor(previousRouteDistance / routeMetrics.length);
     const currentLap = Math.floor(routeDistance / routeMetrics.length);
     if (currentLap > previousLap) {
       lap = currentLap + 1;
       if (currentLap >= raceLaps) finishRace();
     }

    cars.forEach((car) => {
      if (car === playerCar) return;
       car.userData.wheels.forEach((wheel) => { wheel.rotation.x += car.userData.speed * dt / 0.4; });
       if (carCollision(playerCar, car)) {
         const resolved = nearestRoutePoint(playerCar.position.x, playerCar.position.y);
         routeDistance = Math.max(0, resolved.routeDistance + Math.round((routeDistance - resolved.routeDistance) / routeMetrics.length) * routeMetrics.length);
         const pointAfterCollision = routePoint(routeDistance);
         lateralOffset = (playerCar.position.x - pointAfterCollision.x) * (-pointAfterCollision.dy)
           + (playerCar.position.y - pointAfterCollision.y) * pointAfterCollision.dx;
         lateralSpeed = 0;
       }
    });
    localPlayer.position = routeDistance;
    localPlayer.x = playerCar.position.x;
    localPlayer.y = playerCar.position.y;
    localPlayer.heading = heading;
    localPlayer.speed = car.speed;
    if (raceRoom && raceToken && now - lastStateSent > 150) {
      lastStateSent = now;
      const payload = { playerToken: raceToken, position: routeDistance, x: playerCar.position.x, y: playerCar.position.y, heading, speed: car.speed, steering: car.steering };
      if (raceFinished && !localFinishSent) {
        payload.finished = true;
        payload.elapsed = elapsed;
        localFinishSent = true;
      }
      fetch(`/api/races/${encodeURIComponent(raceRoom.code)}/state`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload) }).catch(() => {});
    }
    updateHud();
  }

  const targetPosition = new THREE.Vector3(playerCar.position.x, playerCar.position.y, 29);
  camera.position.lerp(targetPosition, 1 - Math.exp(-dt * 2.5));
  camera.lookAt(playerCar.position.x, playerCar.position.y, 0);
  if (active && frame++ % 2 === 0) renderer.render(scene, camera);
}
requestAnimationFrame(tick);
