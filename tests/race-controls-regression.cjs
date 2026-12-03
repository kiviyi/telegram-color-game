const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/race.js', 'utf8');

class Target {
  constructor(control) { this.dataset = { control }; this.listeners = new Map(); }
  addEventListener(type, listener) {
    if (!this.listeners.has(type)) this.listeners.set(type, []);
    this.listeners.get(type).push(listener);
  }
  emit(type, properties = {}) {
    const event = { preventDefault() {}, ...properties };
    for (const listener of this.listeners.get(type) || []) listener(event);
  }
  setPointerCapture() { throw new Error('Capture unavailable'); }
}
const buttons = Object.fromEntries(['left', 'right', 'accelerate', 'brake'].map(name => [name, new Target(name)]));
const document = new Target();
document.querySelectorAll = () => Object.values(buttons);
const window = new Target();
const context = vm.createContext({ document, window });
vm.runInContext(source.slice(source.indexOf('const controls ='), source.indexOf('const classicRoute =')) +
  source.slice(source.indexOf('function refreshControls('), source.indexOf('function normalizeAngle(')), context);
const pressed = name => vm.runInContext(`controls.${name}`, context);

buttons.accelerate.emit('pointerdown', { pointerId: 1 });
buttons.left.emit('pointerdown', { pointerId: 2 });
assert.ok(pressed('accelerate') && pressed('left'), 'two fingers must work together');
window.emit('pointerup', { pointerId: 1 });
assert.ok(!pressed('accelerate') && pressed('left'), 'release outside button must clear only that finger');
window.emit('pointercancel', { pointerId: 2 });
assert.ok(!pressed('left'), 'cancel outside button must release steering');

buttons.left.emit('pointerdown', { pointerId: 3 });
buttons.left.emit('pointerdown', { pointerId: 4 });
buttons.left.emit('lostpointercapture', { pointerId: 3 });
assert.ok(pressed('left'), 'another finger must keep steering pressed');
buttons.left.emit('lostpointercapture', { pointerId: 4 });
assert.ok(!pressed('left'));

document.emit('keydown', { key: 'w' });
document.emit('keydown', { key: 'ArrowUp' });
buttons.accelerate.emit('pointerdown', { pointerId: 5 });
window.emit('pointerup', { pointerId: 5 });
document.emit('keyup', { key: 'w' });
assert.ok(pressed('accelerate'), 'keyboard sources must survive pointer release and key aliases');
document.emit('keyup', { key: 'ArrowUp' });
assert.ok(!pressed('accelerate'));

for (const interruption of ['blur', 'pagehide', 'visibilitychange']) {
  buttons.left.emit('pointerdown', { pointerId: 6 });
  document.emit('keydown', { key: 'w' });
  if (interruption === 'visibilitychange') {
    document.hidden = true;
    document.emit(interruption);
  } else window.emit(interruption);
  assert.ok(!pressed('left') && !pressed('accelerate'), `${interruption} must clear all inputs`);
  window.emit('pointerup', { pointerId: 99 });
  assert.ok(!pressed('left') && !pressed('accelerate'), 'stale input must not return');
}
console.log('PASS: race multi-touch, lost capture, outside release, keyboard and lifecycle resets');
