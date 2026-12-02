const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const source = fs.readFileSync('web/race.js', 'utf8');
class V2 {
  constructor(x=0,y=0) { this.x=x; this.y=y; }
  dot(v) { return this.x*v.x+this.y*v.y; }
  clone() { return new V2(this.x,this.y); }
  multiplyScalar(s) { this.x*=s; this.y*=s; return this; }
}
class V3 {
  constructor(x,y,z) { Object.assign(this,{x,y,z}); }
  addScaledVector(v,s) { this.x+=v.x*s; this.y+=v.y*s; this.z+=v.z*s; return this; }
}
const context = {THREE:{Vector2:V2},carDimensions:{halfLength:2,halfWidth:1.1}};
vm.createContext(context);
vm.runInContext(source.slice(source.indexOf('function carCollision('),source.indexOf('function resolveMapCollisions(')),context);
for (const speed of [-5,0,23]) {
  const a={position:new V3(0,0,.7),userData:{heading:0,speed},visible:true};
  const b={position:new V3(2,0,.7),userData:{heading:Math.PI,speed:23},visible:true};
  for(let i=0;i<120;i++) {
    b.position.x=a.position.x+1;
    b.position.y=a.position.y;
    assert.equal(context.carCollision(a,b),true,'forced overlap should produce contact');
    for(const car of [a,b]) {
      assert.equal(car.position.z,.7,'collision corrupted model height');
      assert.ok(Object.values(car.position).every(Number.isFinite));
      assert.equal(car.visible,true,'car should remain render-visible after contact');
    }
    assert.ok(Math.abs(a.userData.speed)<=Math.abs(speed),'collision added energy');
  }
}
// Execute the actual networkTarget() calculation with synthetic WAN arrivals.
const begin=source.indexOf('function networkTarget(');
const end=source.indexOf('\nfunction resolveMapCollisions',begin);
const helpers = new Function('THREE', `${source.slice(begin,end)}; return {networkTarget, remotePositionStep, synchronizeStateSequence};`)(
  {MathUtils:{clamp:(v,a,b)=>Math.max(a,Math.min(b,v))}},
);
const {networkTarget, remotePositionStep, synchronizeStateSequence} = helpers;
assert.equal(synchronizeStateSequence(0, 4721), 4721, 'reloaded clients must resume above the server sequence');
assert.equal(synchronizeStateSequence(5000, 4721), 5000, 'late room snapshots must not roll sequence backwards');
  for(const delay of [40,100,200,250]) {
  const packets=[];
  let sequence=0;
  for(let t=0;t<2000;t+=33,sequence++) {
    if((t>=700 && t<1050) || sequence%19===7) continue; // deterministic loss and 350 ms blackout
    const uplinkJitter=[0,12,3,18][sequence%4];
    const downlinkJitter=[8,0,16,2][sequence%4];
    const serverQueue=25-((t+delay+uplinkJitter)%25); // at most one SSE publish tick
    const arrival=t+delay+uplinkJitter+serverQueue+delay+downlinkJitter;
    packets.push({arrival,time:t,x:t*.3,y:0,heading:0,speed:10,sequence});
  }
  packets.sort((a,b)=>a.arrival-b.arrival);
  const samples=[];let lastSequence=-1,lastX=null,maxStep=0,firstMotion=null;
  let rendered={x:0,y:0};
  for(let now=0;now<2200;now+=1000/60) {
    while(packets.length && packets[0].arrival<=now) {
      const p=packets.shift();if(p.sequence<=lastSequence)continue;
      lastSequence=p.sequence;samples.push({...p,time:p.arrival});
    }
    const p=samples.length ? networkTarget(samples[samples.length - 1], now) : null;
    if(!p)continue;
    const next=remotePositionStep(rendered,p.x,p.y,1/60,p.speed);
    assert.ok(Number.isFinite(next.x));
    if(firstMotion===null&&next.x>.05)firstMotion=now;
    if(lastX!==null)maxStep=Math.max(maxStep,Math.hypot(next.x-rendered.x,next.y-rendered.y));
    lastX=next.x;
    rendered=next;
  }
  assert.ok(firstMotion<2*delay+90,`end-to-end motion delay ${firstMotion}ms`);
  assert.ok(maxStep<=.42,`render jump ${maxStep}`);
  console.log(`WAN RTT=${2*delay}ms + jitter/loss/blackout/SSE: first motion=${firstMotion.toFixed(0)}ms, largest rendered step=${maxStep.toFixed(3)}`);
}
// At the end of the buffer, prediction must use the newest sample, then stop.
const sample={time:33,x:.33,y:0,heading:0,speed:10};
assert.ok(networkTarget(sample, 120).x>.33);
assert.ok(networkTarget(sample, 10000).x > 2.72 && networkTarget(sample, 10000).x < 2.73);
const beforeFade=networkTarget(sample, 153).x;
const afterFade=networkTarget(sample, 154).x;
assert.ok(afterFade >= beforeFade && afterFade - beforeFade < .02, 'prediction fade must avoid a stop/start position jump');
assert.ok(remotePositionStep({x:0,y:0}, 100, 0, 1 / 60, 23).x <= .42);
console.log('PASS: 3D collision height, no contact acceleration, WAN jitter and bounded prediction');
