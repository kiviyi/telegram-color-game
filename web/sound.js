// Small generated cues avoid loading audio files on mobile connections.
let context;
let enabled = localStorage.getItem("game-sound") !== "off";
export function soundEnabled() { return enabled; }
export function setSoundEnabled(value) { enabled = value; localStorage.setItem("game-sound", value ? "on" : "off"); }
export function cue(kind) {
  if (!enabled) return;
  try {
    context ||= new (window.AudioContext || window.webkitAudioContext)();
    if (context.state === "suspended") context.resume();
    const settings = {
      shot: [130, 55, .075, .035], hit: [640, 390, .09, .055], hurt: [210, 95, .18, .08],
      reload: [340, 420, .12, .035], lap: [520, 850, .24, .06], finish: [600, 1100, .38, .08],
    }[kind];
    if (!settings) return;
    const [from, to, duration, volume] = settings;
    const oscillator = context.createOscillator();
    const gain = context.createGain();
    oscillator.type = kind === "shot" || kind === "hurt" ? "sawtooth" : "sine";
    oscillator.frequency.setValueAtTime(from, context.currentTime);
    oscillator.frequency.exponentialRampToValueAtTime(to, context.currentTime + duration);
    gain.gain.setValueAtTime(volume, context.currentTime);
    gain.gain.exponentialRampToValueAtTime(.001, context.currentTime + duration);
    oscillator.connect(gain).connect(context.destination);
    oscillator.start();
    oscillator.stop(context.currentTime + duration);
  } catch { /* Audio can be disabled by the browser or the device. */ }
}
