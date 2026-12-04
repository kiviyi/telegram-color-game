import * as THREE from "https://cdn.jsdelivr.net/npm/three@0.170.0/build/three.module.js";
import { GLTFLoader } from "https://cdn.jsdelivr.net/npm/three@0.170.0/examples/jsm/loaders/GLTFLoader.js";
import { cue } from "/sound.js?v=audio-14";

const canvas = document.querySelector("#race-canvas");
const viewport = document.querySelector(".race-viewport");
const loading = document.querySelector("#race-loading");
const message = document.querySelector("#race-message");
const lapLabel = document.querySelector("#race-lap");
const timeLabel = document.querySelector("#race-time");
const bestLabel = document.querySelector("#race-best");
const speedLabel = document.querySelector("#race-speed");
const roomInfo = document.querySelector("#race-room-info");
const leaderboard = document.querySelector("#race-leaderboard");
const leaderboardBody = document.querySelector("#race-leaderboard-body");
const scene = new THREE.Scene();
scene.background = new THREE.Color(0x28623f);

const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, powerPreference: "high-performance" });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.35));
renderer.outputColorSpace = THREE.SRGBColorSpace;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.2;

const camera = new THREE.PerspectiveCamera(52, 1, 0.1, 180);
camera.up.set(0, 1, 0);
const ambient = new THREE.HemisphereLight(0xe5f5dc, 0x26382c, 2.2);
scene.add(ambient);
const sun = new THREE.DirectionalLight(0xffedcd, 3.1);
sun.position.set(-12, -10, 28);
scene.add(sun);
const rain = new THREE.Points(new THREE.BufferGeometry(), new THREE.PointsMaterial({ color: 0x9cc9e8, transparent: true, opacity: 0.55, size: 0.12 }));
const rainPositions = new Float32Array(420 * 3);
for (let i = 0; i < 420; i++) { rainPositions[i * 3] = (Math.random() - 0.5) * 130; rainPositions[i * 3 + 1] = (Math.random() - 0.5) * 110; rainPositions[i * 3 + 2] = Math.random() * 35; }
rain.geometry.setAttribute("position", new THREE.BufferAttribute(rainPositions, 3));
rain.visible = false;
scene.add(rain);
let night = false;
let wet = false;

let track = null;
let playerCar = null;
let cars = [];
let raceRoom = null;
let raceToken = null;
let raceLaps = 3;
let localPlayer = null;
let lastStateSent = 0;
let statePostInFlight = 0;
let latestStatePayload = null;
// A small render buffer absorbs SSE/HTTP jitter. The local car stays immediate;
// only remote cars are rendered slightly behind the newest packet.
let remoteStateQueue = new Map();
const remoteInterpolationDelay = 90;
let stateSequence = 0;
let raceFinished = false;
let localFinishSent = false;
let pendingRaceSession = null;
let active = false;
let running = false;
let elapsed = 0;
let speed = 0;
let heading = 0;
let lap = 1;
let lapStartedAt = 0;
let lapTimes = [];
let routeDistance = 0;
let nextCheckpoint = 0;
let lastTime = 0;
let frame = 0;
const controls = { left: false, right: false, accelerate: false, brake: false };
const pointerControls = new Map();
const keyboardControls = new Map();
const classicRoute = [[-31,-40],[-15,-40],[5,-40],[28,-40],[45,-38],[55,-30],[59,-20],[55,-9],[46,-3],[38,1],[34,9],[36,16],[43,21],[53,25],[60,33],[60,43],[53,50],[42,53],[30,52],[21,47],[14,39],[8,31],[-1,29],[-12,33],[-21,43],[-31,50],[-43,51],[-53,45],[-59,36],[-59,25],[-53,16],[-43,10],[-35,4],[-33,-4],[-38,-11],[-47,-16],[-57,-23],[-61,-32],[-57,-39],[-48,-40]];
const mapResponse = await fetch("/maps.json?v=maps-controls-16");
if (!mapResponse.ok) throw new Error("Не удалось загрузить список карт");
const mapCatalog = await mapResponse.json();
let route = classicRoute;
let currentMap = "classic";
let proceduralTrack = null;
let classicColliders = [];
function buildRouteMetrics() {
  const segments = [];
  let total = 0;
  for (let i = 0; i < route.length; i++) {
    const a = route[i], b = route[(i + 1) % route.length];
    const length = Math.hypot(b[0] - a[0], b[1] - a[1]);
    segments.push({ start: total, length, a, b });
    total += length;
  }
  return { segments, length: total };
}
let routeMetrics = buildRouteMetrics();
const carDimensions = { halfWidth: 1.1, halfLength: 2.0 };
const checkpointSpacing = 14;
const mapColliders = [];
const carColors = [0x1689ed, 0xf47b20, 0x8c4de8, 0x39b978, 0xe34665, 0xe8bc32, 0x38c9c4, 0xb9d6e8];

const storedBest = Number(localStorage.getItem("race-best-ms")) || 0;
bestLabel.textContent = storedBest ? formatTime(storedBest) : "--:--.--";

function makeCar(config) {
  const group = new THREE.Group();
  group.userData.headlamps = [];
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
      if (sourceName.includes("headlamp")) {
        const lampPosition = source.getWorldPosition(new THREE.Vector3()).sub(pivot);
        const lamp = new THREE.SpotLight(0xffe7a6, 0, 28, Math.PI / 6, 0.45, 1.1);
        lamp.position.copy(lampPosition);
        lamp.target.position.set(lampPosition.x, lampPosition.y + 14, lampPosition.z - 0.2);
        group.add(lamp.target, lamp);
        group.userData.headlamps.push(lamp);
        const materials = Array.isArray(part.material) ? part.material : [part.material];
        materials.forEach((material) => {
          if (material?.emissive) {
            material.emissive.setHex(0xffe7a6);
            material.emissiveIntensity = 0;
            part.userData.headlampMaterials ??= [];
            part.userData.headlampMaterials.push(material);
          }
        });
      }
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
  track.traverse((object) => {
    if (!object.isMesh) return;
    const name = `${object.name} ${object.geometry?.name || ""}`.toLowerCase().replace(/[_-]+/g, " ");
    if (name.includes("wide sculpted asphalt circuit")) object.position.y -= 0.08;
    if (name.includes("inner painted edge") || name.includes("outer painted edge")) object.position.y += 0.04;
    object.renderOrder = name.includes("painted edge") ? 2 : 1;
    // Kerbs are solid obstacles; road, ground and painted markings are not.
    if (/racer|wide sculpted asphalt|race grounds|infield lawn|painted edge|starting grid|start finish line/.test(name)) return;
    object.geometry.computeBoundingBox();
    const bounds = new THREE.Box3().setFromObject(object);
    if (bounds.isEmpty() || bounds.max.z < -0.25 || bounds.min.z > 12) return;
    const size = bounds.getSize(new THREE.Vector3());
    const center = bounds.getCenter(new THREE.Vector3());
    if (size.x < 0.35 || size.y < 0.35 || size.x > 32 || size.y > 32) return;
    const kerb = /(?:blue|red)[ -]white apex kerb/.test(name);
    mapColliders.push({ x: center.x, y: center.y, halfWidth: Math.max(kerb ? 0.38 : 0.22, size.x / 2), halfLength: Math.max(kerb ? 0.38 : 0.22, size.y / 2) });
  });
  classicColliders = mapColliders.slice();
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
  clearControls();
  if (!playerCar) return;
  speed = 0;
  heading = Math.atan2(route[1][1] - route[0][1], route[1][0] - route[0][0]);
  lap = 1;
  routeDistance = 0;
  const startOffset = ((localPlayer?.number || 1) - 1) * 2.4;
  nextCheckpoint = 0;
  elapsed = 0;
  lapStartedAt = 0;
  lapTimes = [];
  running = startImmediately;
  raceFinished = false;
  localFinishSent = false;
  message.hidden = true;
  message.textContent = "";
  playerCar.position.set(route[0][0] - Math.sin(heading) * startOffset, route[0][1] + Math.cos(heading) * startOffset, 0.7);
  playerCar.userData.previousPosition = playerCar.position.clone();
  playerCar.rotation.set(0, 0, heading - Math.PI / 2);
  playerCar.userData.speed = 0;
  playerCar.userData.lateralSpeed = 0;
  playerCar.userData.heading = heading;
  playerCar.userData.steering = 0;
  updateHud();
}

function selectRaceMap(name = "classic") {
  if (currentMap === name) return;
  if (proceduralTrack) {
    scene.remove(proceduralTrack);
    proceduralTrack.traverse(object => {
      object.geometry?.dispose();
      if (object.material) object.material.dispose();
    });
    proceduralTrack = null;
  }
  currentMap = name;
  const bestLap = Number(localStorage.getItem(name === "classic" ? "race-best-ms" : `race-best-ms-${name}`)) || 0;
  bestLabel.textContent = bestLap ? formatTime(bestLap) : "--:--.--";
  const definition = mapCatalog.races[name];
  route = definition ? definition.route : classicRoute;
  routeMetrics = buildRouteMetrics();
  track.visible = !definition;
  mapColliders.splice(0, mapColliders.length, ...(definition ? [] : classicColliders));
  if (!definition) return;
  const group = new THREE.Group();
  const ground = new THREE.Mesh(new THREE.PlaneGeometry(220, 220), new THREE.MeshStandardMaterial({ color: definition.ground, roughness: 1 }));
  ground.position.z = -0.15;
  group.add(ground);
  for (const segment of routeMetrics.segments) {
    const dx = segment.b[0] - segment.a[0], dy = segment.b[1] - segment.a[1];
    const angle = Math.atan2(dy, dx);
    const road = new THREE.Mesh(new THREE.PlaneGeometry(segment.length + 0.5, 12), new THREE.MeshStandardMaterial({ color: definition.road, roughness: 0.95 }));
    road.position.set((segment.a[0] + segment.b[0]) / 2, (segment.a[1] + segment.b[1]) / 2, 0);
    road.rotation.z = angle;
    group.add(road);
    const bend = new THREE.Mesh(new THREE.CircleGeometry(6, 20), new THREE.MeshStandardMaterial({ color: definition.road }));
    bend.position.set(...segment.a, 0.005);
    group.add(bend);
    for (let distance = 3; distance < segment.length - 2; distance += 6) {
      const dash = new THREE.Mesh(new THREE.PlaneGeometry(2.5, 0.15), new THREE.MeshBasicMaterial({ color: 0xe8dfbd }));
      dash.position.set(segment.a[0] + dx / segment.length * distance, segment.a[1] + dy / segment.length * distance, 0.025);
      dash.rotation.z = angle;
      group.add(dash);
    }
  }
  // Test the entire closed circuit, including bends, before placing scenery.
  const box = (x, y, width, depth, height, color, base = 0) => {
    if (nearestRoutePoint(x, y).distance < 8 + Math.hypot(width, depth) / 2) return null;
    const mesh = new THREE.Mesh(new THREE.BoxGeometry(width, depth, height), new THREE.MeshStandardMaterial({ color, roughness: 0.85 }));
    mesh.position.set(x, y, base + height / 2);
    group.add(mesh);
    return mesh;
  };
  if (name === "harbor") {
    // A waterfront loop: docks on the east, container yards inland.
    const water = new THREE.Mesh(new THREE.PlaneGeometry(43, 210), new THREE.MeshStandardMaterial({ color: 0x287c9b, roughness: 0.25, metalness: 0.35 }));
    water.position.set(86, 0, -0.05);
    group.add(water);
    for (const y of [-42, -8, 26, 60]) {
      box(78, y, 26, 8, 0.5, 0xb7a58a);
      box(94, y, 17, 6, 3.5, 0x263746);
      box(94, y, 9, 4, 2, 0xf0e0bd, 3.5);
      for (const x of [66, 80]) box(x, y + 5, 1, 1, 4, 0xe8af3f);
      box(66, y + 5, 1.4, 1.4, 18, 0xe8af3f);
      box(76, y + 5, 24, 1.4, 1.4, 0xe8af3f, 17);
    }
    for (let x = -80; x <= 35; x += 15) {
      for (let y = -66; y <= 66; y += 15) {
        const color = [0xc85e3f, 0x377f99, 0xc8a343][Math.abs(x + y) % 3];
        const container = box(x, y, 10, 5, 3.2, color);
        if (!container) continue;
        if ((x + y) % 2 === 0) box(x, y, 10, 5, 3.2, 0x467e8b, 3.2);
        for (let rib = -4; rib <= 4; rib += 2) box(x + rib, y - 2.55, 0.15, 0.15, 3, 0xdee0ce);
      }
    }
  } else {
    // A sandstone slalom framed by mesas, layered cliffs and desert plants.
    for (let x = -90; x <= 90; x += 18) {
      for (let y = -80; y <= 80; y += 18) {
        const height = 8 + Math.abs(x * 3 + y * 7) % 17;
        const mesa = box(x, y, 13, 12, height, 0x9c5034);
        if (!mesa) continue;
        box(x, y, 14, 13, 1.3, 0xdd9a61, height * 0.55);
        box(x, y, 10, 9, 1.6, 0xe9ba7e, height);
      }
    }
    for (let i = 0; i < 54; i++) {
      const x = Math.sin(i * 13.7) * 78, y = Math.cos(i * 7.3) * 78;
      box(x, y, 0.9, 0.9, 4, 0x486c44);
      box(x + 0.9, y, 1.8, 0.6, 0.7, 0x486c44, 2.4);
    }
    // Monumental arch outside the racing line, visible from the hairpins.
    box(-92, -14, 5, 6, 20, 0xb96840);
    box(-92, 14, 5, 6, 20, 0xb96840);
    box(-92, 0, 5, 34, 4, 0xda9460, 19);
  }
  const line = new THREE.Mesh(new THREE.PlaneGeometry(0.7, 12), new THREE.MeshBasicMaterial({ color: 0xffffff }));
  line.position.set(...route[0], 0.035);
  line.rotation.z = Math.atan2(route[1][1] - route[0][1], route[1][0] - route[0][0]);
  group.add(line);
  scene.add(group);
  proceduralTrack = group;
}

function setRaceSession({ room, token }) {
  if (!track) {
    pendingRaceSession = { room, token };
    return;
  }
  pendingRaceSession = null;
  selectRaceMap(room.map);
  const previousRoom = raceRoom;
  const previousRoster = previousRoom?.players.map((player) => player.token).join(":");
  raceRoom = room;
  raceToken = token;
  raceLaps = room.laps;
  const current = room.players.find((player) => player.token === token);
  if (!current) return;
  stateSequence = synchronizeStateSequence(stateSequence, current.stateSequence);
  const roster = room.players.map((player) => player.token).join(":");
  const rosterChanged = roster !== previousRoster;
  if (!playerCar || localPlayer?.token !== token || rosterChanged) {
    cars.forEach((car) => scene.remove(car));
    cars = room.players.map((player, index) => makeCar({
      prefix: index % 2 ? "Tangerine racer" : "Azure racer",
      color: carColors[index % carColors.length],
    }));
    cars.forEach((car, index) => { car.userData.playerNumber = index + 1; });
    cars.forEach((car) => scene.add(car));
    remoteStateQueue = new Map();
    playerCar = cars[room.players.findIndex((player) => player.token === token)];
    localPlayer = current;
    stateSequence = Math.max(0, Number(current.stateSequence ?? -1));
    if (room.round === 1 || rosterChanged) applyConditions(room.timeOfDay === "night", room.weather === "rain");
    resetRace(room.started);
  }
  localPlayer = current;
  if (previousRoom && previousRoom.round !== room.round) {
    remoteStateQueue.clear();
    cars.forEach((car) => {
      if (car !== playerCar) car.userData.networkInitialized = false;
    });
  }
  if (!rosterChanged && room.started && (!previousRoom?.started || room.round !== previousRoom.round)) resetRace(true);
  if (!rosterChanged && previousRoom?.round !== room.round && room.changingConditions) applyConditions(room.timeOfDay === "night", room.weather === "rain");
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
  roomInfo.textContent = `Комната ${room.code} · ${mapCatalog.races[room.map]?.name || "Классика"} · ${room.players.length}/${room.maxPlayers} · кругов ${room.laps} · ${room.timeOfDay === "night" ? "ночь" : "день"} · ${room.weather === "rain" ? "дождь" : "сухо"}${room.changingConditions ? " · условия меняются по кругам" : ""}`;
  roomInfo.title = mapCatalog.races[room.map]?.feature || "";
  applyConditions(room.timeOfDay === "night", room.weather === "rain");
  renderLeaderboard(room);
  document.querySelector("#race-lap").textContent = `${Math.min(lap, raceLaps)} / ${raceLaps}`;
  const otherPlayers = room.players.filter((player) => player.number !== me.number);
  otherPlayers.forEach((remote) => {
    const car = cars[remote.number - 1];
    if (!car) return;
      const snapshot = remoteStateQueue.get(remote.number);
      const stamp = performance.now();
      const sequence = Number(remote.stateSequence ?? -1);
      if (!snapshot || sequence > snapshot[snapshot.length - 1].sequence) {
        const samples = snapshot || [];
        samples.push({
          x: remote.x, y: remote.y, heading: remote.heading,
          speed: remote.speed, steering: remote.steering || 0,
          sequence, time: stamp,
        });
        // Keeping a few samples is enough for interpolation without retaining
        // stale room snapshots during a long race.
        while (samples.length > 8) samples.shift();
        remoteStateQueue.set(remote.number, samples);
      }
      car.visible = true;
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
    message.innerHTML = `<strong>Вы финишировали</strong><p>Время: ${formatTime(me.elapsed || elapsed)}</p><p>Ожидаем остальных: ${finishedCount}/${room.players.length}</p><button type="button" data-race-action="exit">Выйти</button>`;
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
window.addEventListener("race:conditions-changed", (event) => {
  const room = event.detail;
  raceRoom = { ...raceRoom, ...room };
  applyConditions(room.timeOfDay === "night", room.weather === "rain");
});

function refreshControls() {
  Object.keys(controls).forEach((key) => { controls[key] = false; });
  for (const control of keyboardControls.values()) controls[control] = true;
  for (const control of pointerControls.values()) controls[control] = true;
}
function clearControls() {
  pointerControls.clear();
  keyboardControls.clear();
  Object.keys(controls).forEach((key) => { controls[key] = false; });
}
document.addEventListener("keydown", (event) => {
  const key = event.key.toLowerCase();
  const map = { arrowleft: "left", a: "left", arrowright: "right", d: "right", arrowup: "accelerate", w: "accelerate", arrowdown: "brake", s: "brake", " ": "brake" };
  if (map[key]) { event.preventDefault(); keyboardControls.set(key, map[key]); refreshControls(); }
});
document.addEventListener("keyup", (event) => {
  const key = event.key.toLowerCase();
  const map = { arrowleft: "left", a: "left", arrowright: "right", d: "right", arrowup: "accelerate", w: "accelerate", arrowdown: "brake", s: "brake", " ": "brake" };
  if (map[key]) { keyboardControls.delete(key); refreshControls(); }
});
document.querySelectorAll("[data-control]").forEach((button) => {
  const control = button.dataset.control;
  button.addEventListener("pointerdown", (event) => {
    event.preventDefault();
    pointerControls.set(event.pointerId, control);
    refreshControls();
    try { button.setPointerCapture(event.pointerId); } catch { /* synthetic or unsupported pointer capture */ }
  });
  for (const eventName of ["pointerup", "pointercancel", "lostpointercapture"]) button.addEventListener(eventName, (event) => {
    pointerControls.delete(event.pointerId);
    refreshControls();
  });
});
window.addEventListener("pointerup", (event) => {
  if (pointerControls.delete(event.pointerId)) refreshControls();
}, true);
window.addEventListener("pointercancel", (event) => {
  if (pointerControls.delete(event.pointerId)) refreshControls();
}, true);
document.addEventListener("contextmenu", (event) => {
  if (event.target.closest("[data-control]")) event.preventDefault();
});
window.addEventListener("blur", clearControls);
window.addEventListener("pagehide", clearControls);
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

function renderLeaderboard(room) {
  if (!room.leaderboard?.length) {
    leaderboard.hidden = true;
    return;
  }
  leaderboard.hidden = false;
  leaderboard.querySelector("h2").textContent = room.finished ? "Результаты заезда" : "Положение в гонке";
  leaderboardBody.innerHTML = room.leaderboard.map((entry) => {
    const player = room.players.find(player => player.number === entry.number);
    const me = player?.token === localPlayer?.token;
    const progress = entry.finished ? "Финиш" : `Круг ${Math.min(room.laps, (player?.completedLaps || 0) + 1)}/${room.laps}`;
    return `<tr${me ? ' class="race-leaderboard-you"' : ""}><td>${entry.place}</td><td>${player?.bot ? "Бот" : "Участник"} ${entry.number}${me ? " (вы)" : ""}</td><td>${progress}</td><td>${entry.bestLap == null ? "--:--.--" : formatTime(entry.bestLap)}</td><td>${entry.elapsed == null ? "--:--.--" : formatTime(entry.elapsed)}</td></tr>`;
  }).join("");
}

function applyConditions(isNight, isWet) {
  night = isNight;
  wet = isWet;
  scene.background.setHex(night ? 0x07111f : 0x28623f);
  ambient.intensity = night ? 0.42 : 2.2;
  ambient.color.setHex(night ? 0x7896c4 : 0xe5f5dc);
  sun.intensity = night ? 0.18 : 3.1;
  sun.color.setHex(night ? 0x6d83b4 : 0xffedcd);
  rain.visible = wet;
  cars.forEach((car) => {
    car.userData.headlamps?.forEach((lamp) => { lamp.intensity = night ? 18 : 0; });
    car.traverse((part) => part.userData.headlampMaterials?.forEach((material) => { material.emissiveIntensity = night ? 2.5 : 0; }));
  });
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
    if (overlap <= 0) {
      a.userData.collisionWith = null;
      return false;
    }
    if (overlap < smallestOverlap) {
      smallestOverlap = overlap;
      collisionNormal = axis.clone().multiplyScalar(signedDistance < 0 ? -1 : 1);
    }
  }
  // Vector2 has no z: passing it to Vector3.addScaledVector poisons z with NaN.
  a.position.x += collisionNormal.x * Math.min(smallestOverlap + 0.002, 0.6);
  a.position.y += collisionNormal.y * Math.min(smallestOverlap + 0.002, 0.6);
  const velocityAX = Math.cos(a.userData.heading || 0) * a.userData.speed;
  const velocityAY = Math.sin(a.userData.heading || 0) * a.userData.speed;
  const velocityBX = Math.cos(b.userData.heading || 0) * b.userData.speed;
  const velocityBY = Math.sin(b.userData.heading || 0) * b.userData.speed;
  const closingSpeed = (velocityAX - velocityBX) * collisionNormal.x + (velocityAY - velocityBY) * collisionNormal.y;
  if (closingSpeed < 0) a.userData.speed *= 0.45;
  // Collision resolution never removes either car from the render tree. This
  // also restores visibility if a transient state hid one of them.
  a.visible = true;
  b.visible = true;
  return true;
}
function networkTarget(network, now) {
  const age = THREE.MathUtils.clamp((now - network.time) / 1000, 0, 1.5);
  const predictionTime = Math.min(age, 0.12) + 0.12 * (1 - Math.exp(-Math.max(0, age - 0.12) / 0.12));
  const travel = network.speed * predictionTime;
  return {
    x: network.x + Math.cos(network.heading) * travel,
    y: network.y + Math.sin(network.heading) * travel,
    heading: network.heading,
    speed: network.speed,
  };
}
function remoteRenderTarget(samples, now) {
  if (!samples?.length) return null;
  const renderTime = now - remoteInterpolationDelay;
  if (samples.length === 1 || renderTime <= samples[0].time) {
    return { ...samples[0], x: samples[0].x, y: samples[0].y };
  }
  for (let index = 1; index < samples.length; index++) {
    const next = samples[index];
    const previous = samples[index - 1];
    if (renderTime > next.time) continue;
    const span = Math.max(1, next.time - previous.time);
    const alpha = THREE.MathUtils.clamp((renderTime - previous.time) / span, 0, 1);
    return {
      x: THREE.MathUtils.lerp(previous.x, next.x, alpha),
      y: THREE.MathUtils.lerp(previous.y, next.y, alpha),
      heading: normalizeAngle(previous.heading + normalizeAngle(next.heading - previous.heading) * alpha),
      speed: THREE.MathUtils.lerp(previous.speed, next.speed, alpha),
      steering: THREE.MathUtils.lerp(previous.steering, next.steering, alpha),
    };
  }
  // The newest packet is allowed a short prediction tail so a packet gap does
  // not make the car stop and restart. remotePositionStep still bounds motion.
  return networkTarget(samples[samples.length - 1], renderTime);
}
function synchronizeStateSequence(localSequence, serverSequence) {
  const acceptedSequence = Number(serverSequence);
  return Number.isFinite(acceptedSequence) ? Math.max(localSequence, acceptedSequence) : localSequence;
}
function remotePositionStep(position, targetX, targetY, dt, targetSpeed) {
  const deltaX = targetX - position.x;
  const deltaY = targetY - position.y;
  const error = Math.hypot(deltaX, deltaY);
  const blend = error > 8 ? 0.45 : 1 - Math.exp(-dt * 20);
  let stepX = deltaX * blend;
  let stepY = deltaY * blend;
  const maxStep = Math.max(0.14, Math.min(0.42, Math.abs(targetSpeed) * dt * 0.75 + 0.14));
  const stepLength = Math.hypot(stepX, stepY);
  if (stepLength > maxStep) {
    const scale = maxStep / stepLength;
    stepX *= scale;
    stepY *= scale;
  }
  return { x: position.x + stepX, y: position.y + stepY };
}
function resolveMapCollisions(car) {
  let collided = false;
  for (const obstacle of mapColliders) {
    const dx = car.position.x - obstacle.x;
    const dy = car.position.y - obstacle.y;
    const angle = car.userData.heading || 0;
    const forward = new THREE.Vector2(Math.cos(angle), Math.sin(angle));
    const side = new THREE.Vector2(-forward.y, forward.x);
    const axes = [forward, side, new THREE.Vector2(1, 0), new THREE.Vector2(0, 1)];
    const overlaps = axes.map((axis) => {
      const carRadius = carDimensions.halfLength * Math.abs(axis.dot(forward)) + carDimensions.halfWidth * Math.abs(axis.dot(side));
      const obstacleRadius = obstacle.halfWidth * Math.abs(axis.x) + obstacle.halfLength * Math.abs(axis.y);
      return [axis, carRadius + obstacleRadius - Math.abs(dx * axis.x + dy * axis.y)];
    });
    if (overlaps.some(([, depth]) => depth <= 0)) continue;
    const [axis, depth] = overlaps.reduce((smallest, overlap) => overlap[1] < smallest[1] ? overlap : smallest);
    const direction = dx * axis.x + dy * axis.y < 0 ? -1 : 1;
    car.position.x += axis.x * direction * (depth + 0.002);
    car.position.y += axis.y * direction * (depth + 0.002);
    car.userData.speed *= 0.72;
    car.userData.lateralSpeed *= 0.45;
    collided = true;
  }
  return collided;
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
  cue("finish");
  running = false;
  raceFinished = true;
  const bestLap = Math.min(...lapTimes);
  const oldBest = Number(localStorage.getItem(currentMap === "classic" ? "race-best-ms" : `race-best-ms-${currentMap}`)) || 0;
  if (!oldBest || bestLap < oldBest) {
    localStorage.setItem(currentMap === "classic" ? "race-best-ms" : `race-best-ms-${currentMap}`, String(Math.round(bestLap)));
    bestLabel.textContent = formatTime(bestLap);
  }
  message.innerHTML = `ФИНИШ<br><span>${formatTime(elapsed)}</span>`;
  message.hidden = false;
}

function tick(now) {
  requestAnimationFrame(tick);
  const dt = Math.min((now - (lastTime || now)) / 1000, 0.04);
  lastTime = now;
  if (!track || !playerCar) return;
  if (active && running && raceRoom?.started && !localPlayer?.finished) {
    if (!lapStartedAt) lapStartedAt = elapsed;
    elapsed += dt * 1000;
    const accelerating = controls.accelerate ? 1 : 0;
    const braking = controls.brake ? 1 : 0;
    const car = playerCar.userData;
    const grip = wet ? 0.48 : 1;
    if (accelerating) {
      car.speed += (car.speed < 0 ? 23 : 13) * dt;
    } else if (braking) {
      car.speed -= (car.speed > 0 ? (wet ? 11 : 23) : car.speed > -5 ? 4 : 0) * dt;
    } else if (Math.abs(car.speed) > 0) {
      car.speed -= Math.sign(car.speed) * (wet ? 1.9 : 3.4) * dt;
    }
    car.speed = THREE.MathUtils.clamp(car.speed, -5, 23);
    const steering = Number(controls.right) - Number(controls.left);
    car.steering = THREE.MathUtils.damp(car.steering, steering, 9, dt);
    const steeringGrip = Math.min(1, Math.abs(car.speed) / 4) * grip;
    const yawInput = -car.steering * steeringGrip * Math.sign(car.speed) * (1.25 + Math.abs(car.speed) * 0.05) * dt;
    heading = normalizeAngle(heading + yawInput - car.lateralSpeed * 0.018 * dt);
    const movement = car.speed * dt;
    const lateralAcceleration = -Math.sin(heading) * car.steering * Math.abs(car.speed) * (wet ? 0.9 : 0.28);
    car.lateralSpeed += lateralAcceleration * dt;
    car.lateralSpeed *= Math.exp(-(wet ? 0.7 : 3.8) * grip * dt);
    playerCar.position.x += Math.cos(heading) * movement - Math.sin(heading) * car.lateralSpeed * dt;
    playerCar.position.y += Math.sin(heading) * movement + Math.cos(heading) * car.lateralSpeed * dt;
    car.heading = heading;
    resolveMapCollisions(playerCar);
    const nearest = nearestRoutePoint(playerCar.position.x, playerCar.position.y);
    const projectedDistance = nearest.routeDistance
      + Math.round((routeDistance - nearest.routeDistance) / routeMetrics.length) * routeMetrics.length;
    if (nearest.distance <= 7 && projectedDistance >= routeDistance - 1 && projectedDistance <= routeDistance + movement * 1.5) {
      const lapBase = (lap - 1) * routeMetrics.length;
      const nextGateDistance = nextCheckpoint < Math.floor(routeMetrics.length / checkpointSpacing)
        ? lapBase + (nextCheckpoint + 1) * checkpointSpacing
        : lapBase + routeMetrics.length;
      routeDistance = Math.max(routeDistance, Math.min(projectedDistance, nextGateDistance));
    }
    const nearestAfterMove = nearestRoutePoint(playerCar.position.x, playerCar.position.y);
    const point = routePoint(nearestAfterMove.routeDistance);
    const offsetX = playerCar.position.x - point.x;
    const offsetY = playerCar.position.y - point.y;
    const lateralOffset = offsetX * -point.dy + offsetY * point.dx;
    const roadExcess = Math.max(0, Math.abs(lateralOffset) - 5.8);
    if (roadExcess > 0) car.speed *= Math.exp(-dt * Math.min(1.2, roadExcess * 0.12));
    if (roadExcess > 0) {
      const correction = Math.min(roadExcess * (wet ? 0.035 : 0.08), car.speed * dt * (wet ? 0.07 : 0.18));
      playerCar.position.x += Math.sign(lateralOffset) * point.dy * correction;
      playerCar.position.y -= Math.sign(lateralOffset) * point.dx * correction;
    }
    car.heading = heading;
    playerCar.position.z = 0.7;
    playerCar.rotation.z = heading - Math.PI / 2;
    const previousPosition = playerCar.userData.previousPosition || playerCar.position.clone();
    const checkpointCount = Math.floor(routeMetrics.length / checkpointSpacing);
    for (let checks = 0; checks < 2; checks++) {
      const gateDistance = nextCheckpoint < checkpointCount ? (nextCheckpoint + 1) * checkpointSpacing : 0;
      const gate = routePoint(gateDistance);
      const before = (previousPosition.x - gate.x) * gate.dx + (previousPosition.y - gate.y) * gate.dy;
      const after = (playerCar.position.x - gate.x) * gate.dx + (playerCar.position.y - gate.y) * gate.dy;
      if (before >= 0 || after < 0 || after - before < 1e-6) break;
      const fraction = -before / (after - before);
      const crossingX = previousPosition.x + (playerCar.position.x - previousPosition.x) * fraction;
      const crossingY = previousPosition.y + (playerCar.position.y - previousPosition.y) * fraction;
      const lateral = (crossingX - gate.x) * -gate.dy + (crossingY - gate.y) * gate.dx;
      if (Math.abs(lateral) > 8) break;
      if (nextCheckpoint < checkpointCount) nextCheckpoint++;
      else {
        lapTimes.push(elapsed - lapStartedAt);
        lapStartedAt = elapsed;
        lap++;
        if (lap <= raceLaps) cue("lap");
        nextCheckpoint = 0;
        if (lap > raceLaps) finishRace();
      }
    }
    playerCar.userData.previousPosition = playerCar.position.clone();
    speed = car.speed;
    playerCar.userData.wheels.forEach((wheel) => { wheel.rotation.x += car.speed * dt / 0.4; });
    playerCar.userData.steeredWheels.forEach((pivot) => { pivot.rotation.z = -car.steering * 0.38; });

    cars.forEach((car) => {
      if (car === playerCar) return;
      const network = remoteStateQueue.get(car.userData.playerNumber);
      const target = remoteRenderTarget(network, now);
      if (target) {
        car.userData.speed = target.speed;
        car.userData.heading = target.heading;
        if (!car.userData.networkInitialized) {
          car.position.set(target.x, target.y, 0.7);
          car.userData.renderHeading = target.heading;
          car.userData.networkInitialized = true;
        } else {
          const next = remotePositionStep(car.position, target.x, target.y, dt, target.speed);
          const distance = Math.hypot(next.x - car.position.x, next.y - car.position.y);
          const steps = Math.min(32, Math.max(1, Math.ceil(distance / 0.35)));
          const startX = car.position.x;
          const startY = car.position.y;
          let contact = false;
          for (let step = 1; step <= steps; step++) {
            const fraction = step / steps;
            car.position.x = THREE.MathUtils.lerp(startX, next.x, fraction);
            car.position.y = THREE.MathUtils.lerp(startY, next.y, fraction);
            if (carCollision(playerCar, car)) {
              contact = true;
              routeDistance = Math.max(0, routeDistance - movement * 0.5);
              break;
            }
          }
          if (!contact) {
            car.position.x = next.x;
            car.position.y = next.y;
          }
          car.userData.renderHeading = normalizeAngle(
            car.userData.renderHeading
              + normalizeAngle(target.heading - car.userData.renderHeading) * (1 - Math.exp(-dt * 28)),
          );
        }
      }
      car.visible = true;
      car.position.z = 0.7;
      const renderHeading = car.userData.renderHeading ?? car.userData.heading ?? 0;
      car.rotation.z = renderHeading - Math.PI / 2;
      car.userData.wheels.forEach((wheel) => { wheel.rotation.x += car.userData.speed * dt / 0.4; });
    });
    playerCar.visible = true;
    localPlayer.position = routeDistance;
    localPlayer.x = playerCar.position.x;
    localPlayer.y = playerCar.position.y;
    localPlayer.heading = heading;
    localPlayer.speed = car.speed;
    if (raceRoom && raceToken && now - lastStateSent > 33) {
      lastStateSent = now;
      const completedLaps = Math.max(0, lap - 1);
      const payload = { playerToken: raceToken, sequence: ++stateSequence, position: routeDistance, x: playerCar.position.x, y: playerCar.position.y, heading, speed: car.speed, steering: car.steering, completedLaps, crossedLap: completedLaps > (raceRoom.conditionLap || 0) };
      latestStatePayload = payload;
      flushRaceState();
    }
    updateHud();
  }

  if (raceFinished && raceRoom && raceToken && !localFinishSent && now - lastStateSent > 33) {
    lastStateSent = now;
    const bestLap = lapTimes.length ? Math.min(...lapTimes) : elapsed;
    latestStatePayload = { playerToken: raceToken, sequence: ++stateSequence, position: routeDistance, x: playerCar.position.x, y: playerCar.position.y, heading, speed: 0, steering: 0, finished: true, elapsed, bestLap };
    flushRaceState();
  }

  const targetPosition = new THREE.Vector3(playerCar.position.x, playerCar.position.y, 29);
  camera.position.lerp(targetPosition, 1 - Math.exp(-dt * 2.5));
  camera.lookAt(playerCar.position.x, playerCar.position.y, 0);
  if (active) renderer.render(scene, camera);
}

function flushRaceState() {
   // Never queue several old snapshots. The next request always carries the
   // newest frame, which keeps server order and network latency predictable.
   if (statePostInFlight || !latestStatePayload || !raceRoom || !raceToken || !active) return;
  const payload = latestStatePayload;
  latestStatePayload = null;
  statePostInFlight++;
  const sessionCode = raceRoom.code;
  const sessionToken = raceToken;
  const sessionRound = raceRoom.round;
  payload.round = sessionRound;
  const signal = typeof AbortSignal !== "undefined" && typeof AbortSignal.timeout === "function" ? AbortSignal.timeout(2000) : undefined;
  fetch(`/api/races/${encodeURIComponent(sessionCode)}/state`, {
      method: "POST",
      signal,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    }).then(async (response) => {
      if (!response.ok) return;
      const data = await response.json();
      if (!active || raceToken !== sessionToken || raceRoom?.code !== sessionCode || raceRoom.round !== sessionRound) return;
      if (data.room) window.dispatchEvent(new CustomEvent("race:session-snapshot", {
        detail: { room: data.room, token: sessionToken, code: sessionCode },
      }));
      if (payload.finished) {
        const me = data.room?.players?.find((player) => player.token === raceToken);
        if (me?.finished) localFinishSent = true;
      }
    }).catch(() => {}).finally(() => {
      statePostInFlight--;
      if (latestStatePayload) flushRaceState();
    });
}
requestAnimationFrame(tick);
