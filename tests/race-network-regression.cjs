const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');

const source = fs.readFileSync('web/game.js', 'utf8');
new vm.Script(source);
const listeners = new Map();
const events = [];
const requests = [];
let poll;
let reply = async () => ({ room: { code: 'TEST', revision: 1, started: true } });
let status = 200;
const context = vm.createContext({
  window: {
    EventSource: class { constructor() { throw new Error('SSE must not be used'); } },
    addEventListener: (type, listener) => listeners.set(type, listener),
    dispatchEvent(event) {
      events.push(event);
      listeners.get(event.type)?.(event);
    },
  },
  CustomEvent: class { constructor(type, options) { this.type = type; this.detail = options.detail; } },
  Event: class { constructor(type) { this.type = type; } },
  setInterval: (fn) => { poll = fn; return 1; },
  clearInterval() {},
  fetch: async (url) => {
    requests.push(url);
    return { ok: status === 200, status, json: () => reply() };
  },
});
const network = source.slice(source.indexOf('function startRacePolling()'), source.indexOf('async function continueRace()'));
vm.runInContext(`
  const api = path => path;
  let raceRoom = { code: 'TEST', revision: 0, started: false };
  let raceToken = 'token', racePollingGeneration = 0, racePollTimer;
  let raceConditionLap = 0;
  ${network}
`, context);
const flush = async () => { for (let i = 0; i < 20; i++) await Promise.resolve(); };

(async () => {
  vm.runInContext('startRacePolling()', context);
  await flush();
  assert.equal(vm.runInContext('raceRoom.started', context), true, 'creator must see the guest join');
  assert.ok(requests.every(url => url.endsWith('/snapshot')));

  // HTTP responses keep flowing even when EventSource is supported.
  reply = async () => ({ room: { code: 'TEST', revision: 2, finished: true } });
  await poll();
  assert.equal(vm.runInContext('raceRoom.finished', context), true);
  reply = async () => ({ room: { code: 'TEST', revision: 1, started: false } });
  await poll();
  assert.equal(vm.runInContext('raceRoom.revision', context), 2, 'late snapshots must not roll back the room');

  reply = async () => { throw new Error('network failure'); };
  await poll();
  reply = async () => ({ room: { code: 'TEST', revision: 3, round: 2 } });
  await poll();
  assert.equal(vm.runInContext('raceRoom.round', context), 2, 'polling must recover after failure');

  let resolve;
  reply = () => new Promise(done => { resolve = done; });
  const pending = poll();
  await flush();
  const count = requests.length;
  await poll();
  assert.equal(requests.length, count, 'snapshot requests must not overlap');
  vm.runInContext('racePollingGeneration++; raceRoom = { code: "NEXT", revision: 0 };', context);
  resolve({ room: { code: 'TEST', revision: 99 } });
  await pending;
  assert.equal(vm.runInContext('raceRoom.code', context), 'NEXT', 'old responses must not affect a new session');

  status = 404;
  vm.runInContext('startRacePolling()', context);
  await flush();
  assert.equal(events.at(-1).type, 'race:closed');
  console.log('PASS: HTTP join/start, finish, stale revisions, retry, next round, no overlap, stale session, room closure');
})().catch(error => { console.error(error); process.exitCode = 1; });
