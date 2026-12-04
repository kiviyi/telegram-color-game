// Run with: deno run -A tests/browser-regression.mjs
import { chromium } from "npm:playwright@1.65.2";
import assert from "node:assert/strict";
const base = Deno.env.get("GAME_TEST_URL") || "http://127.0.0.1:5055";
const browser = await chromium.launch({ channel: "chrome", headless: true });
const errors = [];
async function pageFor(options = {}) {
  const context = await browser.newContext(options);
  const page = await context.newPage();
  page.on("pageerror", error => errors.push(error.message));
  await page.goto(base);
  return page;
}
async function createShooter(page, map) {
  await page.locator('[data-game="shooter"]').click();
  await page.locator('#shooter-map').selectOption(map);
  await page.locator('#shooter-bot-count').fill('0');
  await page.locator('#shooter-create-form button[type="submit"]').click();
  await page.waitForFunction(() => window.shooterGame?.running && window.shooterGame?.mapRoot);
}
async function touch(page, selector, type, id, x = 200, y = 200) {
  await page.locator(selector).dispatchEvent(type, { pointerId: id, pointerType: 'touch', clientX: x, clientY: y, bubbles: true });
}
try {
  const mobile = await pageFor({ viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true, deviceScaleFactor: 1 });
  await createShooter(mobile, 'depot');
  const initial = await mobile.evaluate(() => ({ yaw: shooterGame.player.yaw, x: shooterGame.player.position.x, z: shooterGame.player.position.z }));
  const joystick = await mobile.locator('#shooter-joystick').boundingBox();
  await touch(mobile, '#shooter-joystick', 'pointerdown', 10, joystick.x + 58, joystick.y + 58);
  await touch(mobile, '#shooter-joystick', 'pointermove', 10, joystick.x + 58, joystick.y + 12);
  await touch(mobile, '#shooter-canvas', 'pointerdown', 11);
  await touch(mobile, '#shooter-canvas', 'pointermove', 11, 260, 220);
  await mobile.waitForTimeout(250);
  await touch(mobile, 'body', 'pointerup', 10);
  await touch(mobile, 'body', 'pointercancel', 11);
  const moved = await mobile.evaluate(() => ({ yaw: shooterGame.player.yaw, x: shooterGame.player.position.x, z: shooterGame.player.position.z }));
  assert.notEqual(moved.yaw, initial.yaw);
  assert.ok(Math.hypot(moved.x - initial.x, moved.z - initial.z) > .1);
  await mobile.getByRole('button', { name: 'Пистолет', exact: true }).click();
  await mobile.waitForTimeout(150);
  const ammo = await mobile.evaluate(() => shooterGame.ammo);
  await touch(mobile, '#shooter-fire', 'pointerdown', 12);
  await mobile.waitForTimeout(100);
  await touch(mobile, 'body', 'pointercancel', 12);
  assert.ok(await mobile.evaluate(() => shooterGame.ammo) < ammo, 'touch must fire semi-auto weapons');
  await mobile.getByRole('button', { name: 'Винтовка', exact: true }).click();
  await touch(mobile, '#shooter-scope', 'pointerdown', 13);
  await touch(mobile, 'body', 'pointerup', 13);
  await mobile.waitForTimeout(400);
  assert.ok(await mobile.evaluate(() => shooterGame.scoped && shooterGame.camera.fov < 28));
  assert.equal(await mobile.locator('#shooter-scope-overlay').isVisible(), true);
  await mobile.evaluate(() => window.dispatchEvent(new Event('blur')));
  assert.equal(await mobile.evaluate(() => shooterGame.scoped), false);
  for (const viewport of [{width:390,height:844}, {width:844,height:390}]) {
    await mobile.setViewportSize(viewport);
    for (const id of ['shooter-fire', 'shooter-scope', 'shooter-jump', 'shooter-reload', 'shooter-frag-button', 'shooter-exit']) {
      const box = await mobile.locator(`#${id}`).boundingBox();
      assert.ok(box && box.x >= 0 && box.y >= 0 && box.x + box.width <= viewport.width && box.y + box.height <= viewport.height, `${id} offscreen`);
      assert.ok(await mobile.locator(`#${id}`).evaluate(el => {
        const b = el.getBoundingClientRect(); return el.contains(document.elementFromPoint(b.x + b.width / 2, b.y + b.height / 2));
      }), `${id} is covered`);
    }
  }
  // Re-enter with another map: listeners must not accumulate (scope toggles once).
  await mobile.locator('#shooter-exit').click();
  assert.equal(await mobile.locator('#shooter-lobby').isVisible(), false);
  assert.equal(await mobile.locator('#game-menu').isVisible(), true);
  await mobile.locator('[data-game="shooter"]').click();
  await mobile.locator('#shooter-map').selectOption('courtyard');
  await mobile.locator('#shooter-create-form button[type="submit"]').click();
  await mobile.waitForFunction(() => window.shooterGame?.mapName === 'courtyard' && document.querySelector('#shooter-loading').hidden);
  await touch(mobile, '#shooter-scope', 'pointerdown', 14);
  await touch(mobile, 'body', 'pointerup', 14);
  assert.equal(await mobile.evaluate(() => shooterGame.scoped), true);
  await mobile.locator('#shooter-exit').click();
  await mobile.locator('[data-game="shooter"]').click();
  await mobile.locator('#shooter-map').selectOption('factory');
  await mobile.locator('#shooter-create-form button[type="submit"]').click();
  await mobile.waitForFunction(() => window.shooterGame?.mapName === 'factory');
  assert.ok(await mobile.evaluate(() => shooterGame.colliders.length) > 700);
  await mobile.locator('#shooter-exit').click();

  const host = await pageFor();
  await createShooter(host, 'depot');
  await host.mouse.move(250, 250);
  await host.mouse.down({ button: 'right' });
  const scopedAmmo = await host.evaluate(() => shooterGame.ammo);
  await host.mouse.down({ button: 'left' });
  await host.waitForFunction(ammo => shooterGame.scoped && shooterGame.ammo < ammo, scopedAmmo);
  await host.mouse.up({ button: 'left' });
  assert.equal(await host.evaluate(() => shooterGame.scoped), true);
  await host.mouse.up({ button: 'right' });
  assert.equal(await host.evaluate(() => shooterGame.scoped), false);
  await host.locator('#shooter-exit').click();
  await host.locator('#game-menu').waitFor({state:'visible'});
  assert.equal(await host.locator('#shooter-lobby').isVisible(), false);
  await host.locator('#sound-toggle').click();
  assert.equal(await host.locator('#sound-toggle').getAttribute('aria-pressed'), 'false');
  await host.reload();
  assert.equal(await host.locator('#sound-toggle').getAttribute('aria-pressed'), 'false');
  await host.locator('#sound-toggle').click();
  const guest = await pageFor();
  await host.locator('#party-name').fill('Ведущий');
  await host.locator('#party-create').click();
  await host.locator('#party-code').filter({hasText:/\d{6}/}).waitFor();
  const partyCode = await host.locator('#party-code').textContent();
  await guest.locator('#party-name').fill('Друг');
  await guest.locator('#party-join-code').fill(partyCode);
  await guest.locator('#party-join').click();
  await guest.locator('#party-lobby').waitFor({state:'visible'});
  await host.locator('#party-players li').filter({hasText:'Друг'}).waitFor();
  await host.locator('#party-championship-toggle').click();
  await host.locator('#party-championship-toggle').filter({hasText:'Завершить чемпионат'}).waitFor();
  assert.match(await host.locator('#party-standings').textContent(), /Ведущий: 0/);
  await host.locator('[data-party-game="bomber"]').click();
  await host.locator('#bomber-create').click();
  await guest.locator('#bomber-game').waitFor({state:'visible'});
  await guest.locator('[data-bomber-action="bomb"]').click();
  await host.waitForFunction(() => document.querySelector('#bomber-message').textContent.includes('Победитель'));
  await host.locator('#back-to-party').click();
  await host.waitForFunction(() => document.querySelector('#party-standings').textContent.includes('Ведущий: 3'));
  assert.match(await host.locator('#party-history').textContent(), /Бомбер:.*Ведущий \+3/);
  await guest.locator('#back-to-party').click();
  await host.locator('#party-championship-toggle').click();
  await host.locator('[data-party-game="racing"]').click();
  await host.locator('#race-create-form button[type="submit"]').click();
  await guest.locator('#racing').waitFor({state:'visible'});
  await host.locator('#race-message').waitFor({state:'hidden'});
  await host.locator('#back-to-party').click();
  await guest.locator('#back-to-party').click();
  await host.locator('#party-lobby').waitFor({state:'visible'});
  await host.locator('[data-party-game="shooter"]').click();
  await host.locator('#shooter-create-form button[type="submit"]').click();
  await guest.locator('#shooter').waitFor({state:'visible'});
  await guest.locator('#back-to-party').click();
  await host.locator('#back-to-party').click();
  await host.locator('[data-party-game="bomber"]').click();
  await host.locator('#bomber-create').click();
  await guest.locator('#bomber-game').waitFor({state:'visible'});
  const firstPosition = await guest.locator('#bomber-board .self').count();
  assert.equal(firstPosition, 1);
  await guest.locator('[data-bomber-action="bomb"]').click();
  await guest.waitForFunction(() => document.querySelectorAll('#bomber-board .floor').length > 0);
  await guest.locator('#back-to-party').click();
  await host.locator('#back-to-party').click();
  await host.locator('[data-party-game="color-track"]').click();
  await host.locator('#create-form button[type="submit"]').click();
  await guest.locator('#game').waitFor({state:'visible'});
  await guest.locator('#back-to-party').click();
  await host.locator('#back-to-party').click();
  await host.locator('#party-leave').click();
  await guest.locator('#party-leave').click();
  for (const game of ['racing', 'shooter']) {
    await host.locator(`[data-game="${game}"]`).click();
    const prefix = game === 'racing' ? 'race' : 'shooter';
    await host.locator(`#${prefix}-public`).check();
    await host.locator(`#${prefix}-player-count`).fill('2');
    await host.locator(`#${prefix}-bot-count`).fill('0');
    await host.locator(`#${prefix}-map`).selectOption(game === 'racing' ? 'harbor' : 'depot');
    await host.locator(`#${prefix}-create-form button[type="submit"]`).click();
    await host.locator(game === 'racing' ? '#racing' : '#shooter').waitFor({state:'visible'});
    if (game === 'racing') {
      await host.locator('#race-leaderboard').waitFor({state:'visible'});
      assert.match(await host.locator('#race-leaderboard').textContent(), /Положение в гонке/);
    }
    const session = await host.evaluate(key => JSON.parse(sessionStorage.getItem(key)), `${prefix}-session`);
    await guest.locator(`[data-game="${game}"]`).click();
    const row = guest.locator('.public-room').filter({hasText: session.code});
    await row.getByRole('button', {name:'Войти', exact:true}).click();
    await guest.locator(game === 'racing' ? '#racing' : '#shooter').waitFor({state:'visible'});
    if (game === 'racing') await host.waitForFunction(() => document.querySelector('#race-message').hidden);
    else await guest.waitForFunction(() => window.shooterGame?.mapName === 'depot');
    await guest.locator(game === 'racing' ? '#race-reset' : '#shooter-exit').click();
    await host.locator(game === 'racing' ? '#race-reset' : '#shooter-exit').click();
    await host.locator('[data-game="racing"]').waitFor({state:'visible'});
    await guest.locator('[data-game="racing"]').waitFor({state:'visible'});
  }
  await host.locator('[data-game="racing"]').click();
  for (const map of ['canyon', 'classic']) {
    await host.locator('#race-player-count').fill('2');
    await host.locator('#race-bot-count').fill('1');
    await host.locator('#race-map').selectOption(map);
    await host.locator('#race-create-form button[type="submit"]').click();
    await host.waitForFunction(() => !document.querySelector('#racing').hidden && document.querySelector('#race-message').hidden && document.querySelector('#race-loading').hidden);
    await host.keyboard.down('w');
    await host.waitForFunction(() => Number(document.querySelector('#race-speed').textContent) > 0);
    await host.keyboard.up('w');
    await host.locator('#race-reset').click();
    await host.locator('[data-game="racing"]').click();
  }
  assert.deepEqual(errors, []);
  console.log('PASS: Chromium desktop + mobile portrait/landscape, all six maps, public room joining, multi-touch, semi-auto fire, sniper scope, re-entry and race acceleration');
} finally {
  await browser.close();
}
