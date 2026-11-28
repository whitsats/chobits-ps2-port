import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { mkdir } from 'node:fs/promises';
import { createRequire } from 'node:module';
import { createInterface } from 'node:readline';
import { fileURLToPath } from 'node:url';

const require = createRequire(import.meta.url);
const { chromium } = require(process.env.WEBGAL_PLAYWRIGHT ?? 'playwright');
const output = new URL('../../.tmp/browser/', import.meta.url);
const chooseNode = '#chooseContainer [data-webgal-target]';

const profiles = {
  desktop: { viewport: { width: 1280, height: 720 } },
  landscape: {
    viewport: { width: 844, height: 390 },
    hasTouch: true,
    isMobile: true,
    userAgent: 'Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 Chrome/142.0 Mobile Safari/537.36',
  },
};

const entries = {
  room: 'setVar:date=1313;\nsetVar:pmo=5;\nsetVar:dy=13;\nsetVar:wdn=二;\nchangeScene:D_room.txt;',
  slot: 'setVar:mo=5;\nsetVar:dy=12;\nsetVar:wd=6;\nsetVar:f402=1;\nchangeScene:W_plan.txt;',
  'slot-exams': 'setVar:mo=14;\nsetVar:dy=9;\nsetVar:wd=6;\nchangeScene:W_plan.txt;',
  map: 'setVar:mo=5;\nsetVar:dy=13;\nsetVar:date=1313;\nsetVar:hour=16;\nsetVar:tc=2;\nsetVar:m0=5000;\n' +
    'setVar:f575=1;\nsetVar:f576=1;\nsetVar:f577=1;\nsetVar:f578=1;\nsetVar:f579=1;\nsetVar:f580=1;\nsetVar:f581=1;\nsetVar:f582=1;\n' +
    'changeScene:D_out.txt;',
  wake: 'changeScene:L_S_01_0401_00.txt;',
  'ending-early': 'setVar:mo=14;\nsetVar:dy=7;\nsetVar:dn=312;\nsetVar:p0=901;\nchangeScene:D_next.txt;',
  'ending-late': 'setVar:mo=14;\nsetVar:dy=21;\nsetVar:dn=326;\nchangeScene:D_next.txt;',
  'ending-rollover': 'setVar:mo=15;\nsetVar:dy=31;\nsetVar:dn=364;\nchangeScene:D_next.txt;',
  'ending-main': 'setVar:mo=11;\nsetVar:dy=13;\nsetVar:dn=226;\nsetVar:f411=1;\nchangeScene:D_next.txt;',
};

const profile = process.env.WEBGAL_VIEW ?? 'desktop';
const cases = process.argv.slice(2);
const endingInputs = [
  {}, { p11: 10, p10: 5 }, { p10: 10, p14: 5 }, { p9: 10, p12: 5 },
  { p13: 10, p9: 5 }, { p14: 10, p12: 5 }, { p0: 901 }, { p6: 301 },
  { f200: 1, f198: 1, f204: 1, f202: 1, f206: 1 },
  { p3: 10 }, { p4: 10 }, {}, { p5: 10 }, { p7: 601 }, { p15: 601 },
];
const endingAlbums = [51, 52, 53, 54, 55, 56, 59, 57, 58, 45, 46, 47, 48, 49, 50];
const endingMatrix = endingInputs.map((_, index) => 'ending-route-' + index);
const suite = cases.length ? cases.flatMap(name => name === 'ending-matrix' ? endingMatrix : name)
  : ['opening', 'wake', 'room', 'slot', 'map'];
const upgrade = suite.includes('release-upgrade');
const previousModules = [
  'index-DTMOf1_E.js', 'initRegister-BEARFig6.js', 'index.es-CYXFtCtQ.js',
  'live2dAssets-BfyXQfx1.js', 'spineAssets-MeaWar1-.js',
];
assert.ok(profiles[profile], 'Unknown WEBGAL_VIEW');
assert.ok(!upgrade || !process.env.WEBGAL_URL, 'Release upgrade needs the local preview server');
await mkdir(output, { recursive: true });

let server;
async function startServer() {
  const source = [
    'from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer',
    'from functools import partial',
    'from pathlib import Path',
    'from subprocess import check_output',
    'from urllib.parse import urlsplit',
    'old_prefix = "1bf4599:port/webgal/"',
    'worker = "/webgal-serviceworker.js"',
    'old_modules = ' + JSON.stringify(previousModules.map(name => '/assets/' + name)),
    'slot_entry = ' + JSON.stringify('setVar:m0=1000;\n' + entries.slot),
    'class UpgradeHandler(SimpleHTTPRequestHandler):',
    '  release = 5',
    '  def do_GET(self):',
    '    if not self.headers.get("Host", "").startswith("chobits.localhost:"):',
    '      return super().do_GET()',
    '    path = urlsplit(self.path).path',
    '    if path == "/release-test.html":',
    '      return self.fixture("text/html", b\'<!doctype html><title>Upgrade test</title><link rel="icon" href="./icons/favicon.ico">\')',
    '    if path in ("/publish-game", "/publish-worker"):',
    '      UpgradeHandler.release = 6 if path == "/publish-game" else 7',
    '      return self.fixture("text/plain", b"published")',
    '    if (path == worker and self.release < 7) or (path in old_modules and self.release == 5):',
    '      return self.fixture("text/javascript", check_output(["git", "show", old_prefix + path[1:]]))',
    '    if path == "/game/scene/D_new2.txt":',
    '      scene = Path(self.directory, "game/scene/D_new2.txt").read_text(encoding="utf-8")',
    '      return self.fixture("text/plain; charset=utf-8", scene.replace("changeScene:D_day.txt;", slot_entry).encode())',
    '    return super().do_GET()',
    '  def fixture(self, kind, data):',
    '    self.send_response(200)',
    '    self.send_header("Content-Type", kind)',
    '    self.send_header("Cache-Control", "no-store")',
    '    self.send_header("Content-Length", str(len(data)))',
    '    self.end_headers()',
    '    self.wfile.write(data)',
    'class PreviewServer(ThreadingHTTPServer): request_queue_size = 128',
    'handler = ' + (upgrade ? 'UpgradeHandler' : 'SimpleHTTPRequestHandler'),
    'server = PreviewServer(("127.0.0.1", 0), partial(handler, directory="port/webgal"))',
    'print(server.server_port, flush=True)',
    'server.serve_forever()',
  ].join('\n');
  server = spawn(process.env.WEBGAL_PYTHON ?? 'python', ['-B', '-c', source], {
    cwd: new URL('../../', import.meta.url),
    stdio: ['ignore', 'pipe', 'ignore'],
    windowsHide: true,
  });
  const lines = createInterface({ input: server.stdout });
  for await (const port of lines) {
    if (/^\d+$/.test(port)) return 'http://127.0.0.1:' + port + '/';
  }
  throw new Error('The WebGAL HTTP server did not start');
}

let browser;
let base;

async function clickStagePoint(page, selector, x, y) {
  const [px, py] = await page.locator(selector).evaluate((element, [fx, fy]) => {
    const { left, top, width, height } = element.getBoundingClientRect();
    return [left + width * fx, top + height * fy];
  }, [x, y]);
  if (profiles[profile].hasTouch) await page.touchscreen.tap(px, py);
  else await page.mouse.click(px, py);
}

async function test(name, run) {
  const context = await browser.newContext(profiles[profile]);
  const page = await context.newPage();
  page.setDefaultTimeout(7000);
  const failures = new Set();
  page.on('pageerror', error => failures.add(error.message));
  page.on('console', message => {
    if (message.type() === 'error') failures.add(message.text());
  });
  page.on('response', response => {
    if (response.status() >= 400) failures.add(response.status() + ' ' + response.url());
  });
  page.on('requestfailed', request => {
    const reason = request.failure()?.errorText;
    if (reason !== 'net::ERR_ABORTED') failures.add(reason + ' ' + request.url());
  });

  const tap = locator => profiles[profile].hasTouch ? locator.tap() : locator.click();
  const target = id => page.locator(
    ':is(#chooseContainer, .room-actions) [data-webgal-target="' + id + '"]:visible',
  );
  const state = () => page.evaluate(() => {
    const info = window.inspectWebGAL();
    return { scene: info.sceneUrl?.split('/').pop(), text: info.state.showText,
      vars: info.state.GameVar, stack: info.sceneStack };
  });
  const screenshot = suffix => page.screenshot({
    path: fileURLToPath(new URL(name + '-' + profile + '-' + suffix + '.png', output)),
  });

  async function advanceTo(predicate, max = 120) {
    for (let step = 0; step < max; step++) {
      const current = await state();
      if (await predicate(current)) return current;
      const choice = page.locator(chooseNode + ':visible').first();
      if (await choice.isVisible()) {
        if (name !== 'wake-full') throw new Error('Unexpected choice ' + await choice.textContent());
        await tap(choice);
      } else {
        await clickStagePoint(page, '#root', .76, .77);
      }
      await page.waitForTimeout(80);
    }
    const current = await state();
    throw new Error('Story stalled at ' + current.scene + ' ' + current.text);
  }

  async function start(url = base) {
    if (entries[name]) {
      await page.route('**/game/scene/D_new2.txt', async route => {
        const original = await route.fetch();
        const text = (await original.text()).replace('changeScene:D_day.txt;',
          'setVar:m0=1000;\n' + entries[name]);
        await route.fulfill({ response: original, body: text });
      });
    }
    if (name === 'wake' || name === 'legacy-wake') {
      await page.route('**/game/scene/L_S_01_0401_00.txt', async route => {
        const original = await route.fetch();
        const text = await original.text();
        const start = text.search(/^setVar:c0=0;\r?\nlabel:explore_start;/m);
        assert.ok(start > 0, 'Missing generated wake entry');
        await route.fulfill({ response: original, body: text.slice(start) });
      });
    }
    await page.goto(url);
    await page.waitForFunction(() => {
      const stage = document.querySelector('#root').getBoundingClientRect();
      return stage.left >= -1 && stage.top >= -1 &&
        stage.right <= innerWidth + 1 && stage.bottom <= innerHeight + 1 &&
        Math.abs(stage.left + stage.width / 2 - innerWidth / 2) < 2;
    });
    await tap(page.getByRole('button', { name: '跳过片头' }));
    await tap(page.getByText('开始游戏', { exact: true }).first());
  }

  try {
    await run({ name, page, start, tap, target, state, screenshot, advanceTo });
    assert.deepEqual([...failures], []);
    console.log('PASS ' + name + ' (' + profile + ')');
  } catch (error) {
    await screenshot('failure').catch(() => {});
    if (failures.size) console.error([...failures]);
    throw error;
  } finally {
    await context.close();
  }
}

const checkWake = async ({ name, page, start, tap, state, screenshot, advanceTo }) => {
  await start();
  const hotspot = part => page.locator('.touch-hotspot[data-part-id="wake_' + part + '"]');
  await advanceTo(() => hotspot('face').isVisible(), 210);
  await page.waitForFunction(() => window.inspectTouchScreen().wakeMaskReady);
  await screenshot('exploration');

  const clickPlane = (x, y) => clickStagePoint(page, '.wake-hit-plane', x, y);
  await clickPlane(.5, .1);
  assert.equal((await state()).vars.c0, 0, 'transparent figure pixel counted');
  const parts = ['face', 'chest', 'other', 'switch', 'face', 'switch'];
  for (const [index, part] of parts.entries()) {
    if (part === 'other') await clickPlane(.84, .45);
    else await tap(hotspot(part));
    if (index === 5) break;
    await advanceTo(() => hotspot('switch').isVisible());
    const { vars } = await state();
    assert.equal(vars.c0, index + 1);
    assert.equal(vars.c1, { other: 0, face: 1, chest: 2, switch: 3 }[part]);
  }
  await page.waitForFunction(() => window.inspectWebGAL().sceneUrl.endsWith('L_S_01_0401_24.txt'));
  assert.equal((await state()).vars.c0, 6);
  assert.equal(await hotspot('switch').count(), 0);
  if (name === 'wake-full') {
    await advanceTo(current => current.text.includes('唧「唧'));
    await advanceTo(current => current.vars.dy === 2);
  }
};

const checks = {
  async opening({ page, tap }) {
    await page.goto(base);
    await page.waitForFunction(() => {
      const video = document.querySelector('video');
      const muted = document.querySelector('.chobits-opening-muted');
      const play = [...document.querySelectorAll('button,div,span')]
        .find(el => el.textContent?.trim() === '播放片头');
      return (video && !video.paused && video.currentTime > 0) || Boolean(muted) || Boolean(play);
    });
    const mutedBtn = page.locator('.chobits-opening-muted');
    const play = page.getByText('播放片头', { exact: true });
    if (await mutedBtn.isVisible().catch(() => false)) {
      await tap(mutedBtn);
    } else if (await play.isVisible().catch(() => false)) {
      await tap(play);
    }
    await page.waitForFunction(() => {
      const video = document.querySelector('video');
      const bgm = document.getElementById('currentBgm');
      return video && !video.paused && video.currentTime > 0 && !video.muted && video.volume > 0 && (!bgm || bgm.paused);
    });
    await page.waitForTimeout(350);
    const duringOp = await page.evaluate(() => {
      const video = document.querySelector('video');
      const bgm = document.getElementById('currentBgm');
      return {
        videoPlaying: Boolean(video && !video.paused && !video.muted && video.volume > 0),
        bgmPaused: !bgm || bgm.paused,
      };
    });
    assert.equal(duringOp.videoPlaying, true, 'Opening video must play with audio');
    assert.equal(duringOp.bgmPaused, true, 'Title BGM must stay paused while opening video plays');
    await tap(page.getByRole('button', { name: '跳过片头' }));
    await page.getByText('开始游戏', { exact: true }).first().waitFor();
    await page.waitForFunction(() => {
      const video = document.querySelector('video');
      const bgm = document.getElementById('currentBgm');
      return !video && bgm && !bgm.paused && bgm.volume > 0;
    });
  },
  wake: checkWake,
  'wake-full': checkWake,
  async room({ page, start, tap, state, screenshot, advanceTo }) {
    await start();
    const toolbar = page.locator('.room-top-toolbar');
    const part = key => page.locator('.touch-hotspot[data-part-id="' + key + '"]');
    await advanceTo(() => toolbar.isVisible());
    await page.waitForTimeout(1150);
    await screenshot('hub');
    assert.equal((await state()).vars.roomHotspotArea, 2);

    let p8 = (await state()).vars.p8;
    for (const key of ['ears_l', 'head', 'ribbon', 'body']) {
      await tap(part(key));
      await advanceTo(() => toolbar.isVisible());
      assert.equal((await state()).vars.p8, ++p8);
      assert.deepEqual((await state()).stack, []);
    }

    for (const [iconId, label] of [
      [901, '点心 / 料理'],
      [902, '书籍阅读'],
      [903, '录像带'],
      [904, '购入物品'],
      [905, '服装换装'],
      [906, '日用品'],
      [907, '贵重物品'],
      [900, '系统与参数'],
    ]) {
      await tap(toolbar.getByRole('button', { name: label, exact: true }));
      await advanceTo(() => toolbar.isVisible());
      assert.equal((await state()).vars.lastIcon, iconId);
    }

    const object = page.locator('.room-hotspot[data-slot="1"]');
    await tap(object);
    await advanceTo(() => toolbar.isVisible());
    assert.equal((await state()).vars.lastRoomHit, 10);

    await tap(page.locator('.room-pan-btn--prev'));
    await advanceTo(async current => Number(current.vars.roomHotspotArea) === 1 && await page.locator('.room-pan-btn--next').isVisible());
    await page.waitForTimeout(1150);
    await screenshot('area1');
    await tap(page.locator('.room-pan-btn--next'));
    await advanceTo(async current => Number(current.vars.roomHotspotArea) === 2 && await page.locator('.room-pan-btn--next').isVisible());
    await tap(page.locator('.room-pan-btn--next'));
    await advanceTo(async current => Number(current.vars.roomHotspotArea) === 3 && await page.locator('.room-pan-btn--prev').isVisible());
    await page.waitForTimeout(1150);
    await screenshot('area3');
    await tap(page.locator('.room-pan-btn--prev'));
    await advanceTo(async current => Number(current.vars.roomHotspotArea) === 2 && await page.locator('.room-pan-btn--prev').isVisible());
  },
  async slot({ name, page, start, tap, target, state, screenshot, advanceTo }) {
    const sequence = process.env.WEBGAL_SLOT_SEQUENCE?.trim();
    const setup = sequence ? sequence.split(',').map(Number) : undefined;
    if (setup) {
      assert.equal(setup.length, 7);
      assert.ok(setup.every(value => [0, 1, 2, 3].includes(value)));
      await page.route('**/game/scene/W_plan.txt', async route => {
        const original = await route.fetch();
        const value = setup.map((item, index) =>
          'setVar:rnd=' + item + ' -when=sty==1&&slotDay==' + index + ';');
        const body = await original.text();
        const marker = 'label:slot_stop;';
        const at = body.indexOf(marker);
        assert.ok(at >= 0, 'slot_stop label missing in W_plan.txt');
        const text = body.slice(0, at) + body.slice(at).replace('setVar:rnd=random(0,3) -when=sty==1;', value.join('\n'));
        await route.fulfill({ response: original, body: text });
      });
    }

    await start();
    const board = page.locator('#slot-machine-layer');
    const startSlot = board.locator('[data-slot-option="slot"]');
    await advanceTo(() => startSlot.isVisible());
    await page.waitForTimeout(950);
    await screenshot('select');
    await tap(startSlot);
    await board.locator('[data-slot-option="slot_stop"]').waitFor();
    await screenshot('rolling');
    const strip = board.locator('.slot-card-spinning').last();
    const animation = await strip.evaluateHandle(node => node.getAnimations()[0]);
    for (let day = 1; day <= 7; day++) {
      const control = day % 2 ? board.locator('.active-cursor') : board.getByRole('button', { name: '停下转轮' });
      await tap(control);
      assert.equal((await state()).vars.slotDay, day);
      assert.equal(await board.locator('.stopped').count(), day);
      if (day < 7 && day > 1) {
        assert.equal(await strip.evaluate((node, original) => node.getAnimations()[0] === original, animation), true);
      }
    }
    const vars = (await state()).vars;
    const plan = Array.from({ length: 7 }, (_, day) => vars['a' + day]);
    if (name === 'slot-exams') {
      assert.deepEqual(plan.slice(0, 3), [7, 7, 7], '2/10–12 must be exams');
      assert.ok(plan.slice(3).every(day => [2, 4, 6].includes(day)), 'locked job appeared');
    }
    const counts = new Map();
    for (const item of plan) counts.set(item, (counts.get(item) || 0) + 1);
    const best = Math.max(...counts.values());
    const chis = Array.from({ length: 7 }, (_, day) => Number(vars['cb' + day] ?? 0)).reduce((a, b) => a + b, 0);
    const bonus = ([0, 0, 0, 0, 100, 500, 1000, 3000][best] +
      [0, 0, 0, 100, 300, 500, 1000, 2000][chis]);
    assert.equal(vars.slotBest, best);
    assert.equal(vars.slotChis, chis);
    assert.equal(vars.slotBonus, bonus);
    assert.equal(vars.m0, 1000 + bonus);
    assert.equal(await board.locator('.slot-reel--streak').count(),
      plan.filter(item => counts.get(item) >= 4).length);
    if (setup) assert.deepEqual(plan, setup.map(value => [2, 6, 1, 4][value]));
    await screenshot('settled');
    await tap(board.getByRole('button', { name: '确认日程' }));
    await page.waitForFunction(() => !window.inspectWebGAL().sceneUrl.endsWith('W_plan.txt'));
    const next = (await state()).vars;
    assert.equal(next.wk, 1);
    assert.equal(next.m0, vars.m0);
  },
  async map({ page, start, tap, target, state, screenshot, advanceTo }) {
    await start();
    const map = page.locator('#map-screen-layer');
    await advanceTo(() => map.locator('.map-screen__pin').first().isVisible());
    await screenshot('overview');
    const visited = new Set();
    let bought = false;
    for (let group = 0; group < 6; group++) {
      const pins = await map.locator('.map-screen__pin').evaluateAll(nodes => nodes.map(node => Number(node.dataset.point)));
      for (const id of pins) {
        visited.add(id);
        await tap(map.locator('.map-screen__pin[data-point="' + id + '"]'));
        const shop = page.locator('.shop-screen');
        await advanceTo(async () => await shop.isVisible() || await map.locator('.map-screen__next').isVisible());
        assert.equal((await state()).vars.lastMap, id);
        if (await shop.isVisible()) {
          if (id === 21) {
            await screenshot('shop');
            const price = await page.locator('.shop-screen__price').nth(1).innerText();
            const amount = Number(price.replace(/[^0-9]/g, ''));
            assert.ok(amount > 0);
            const { vars } = await state();
            const before = vars.m0 + vars.m1;
            const buy = target('shop' + vars.shopId + '_pay');
            await tap(shop.locator('.shop-screen__item[data-index="1"]'));
            await advanceTo(() => buy.isVisible());
            await tap(buy);
            await advanceTo(() => map.locator('.map-screen__next').isVisible());
            const after = (await state()).vars;
            assert.equal(after.m0 + after.m1, before - amount);
            bought = true;
            continue;
          }
          await tap(shop.getByRole('button', { name: '离开商店' }));
          await advanceTo(() => map.locator('.map-screen__next').isVisible());
        }
      }
      await tap(map.getByRole('button', { name: '下一区' }));
      await advanceTo(() => map.locator('.map-screen__pin').first().isVisible());
    }
    assert.equal(visited.size, 26);
    assert.ok(bought, 'supermarket purchase path was not exercised');
    const beforeIsland = Number((await state()).vars.mapPage);
    const targetIsland = beforeIsland === 3 ? 0 : 3;
    await tap(map.locator('.map-island[data-page="' + targetIsland + '"]'));
    await advanceTo(async current => Number(current.vars.mapPage) === targetIsland && await map.locator('.map-screen__home').isVisible());
    await tap(map.getByRole('button', { name: '回家' }));
    await advanceTo(async current => current.scene !== 'D_out.txt');
  },
};
checks['slot-exams'] = checks.slot;

checks['release-upgrade'] = async ({ page, start, tap, target, state, advanceTo }) => {
  const releaseUrl = new URL(base);
  releaseUrl.hostname = 'chobits.localhost';
  await page.goto(new URL('release-test.html', releaseUrl).href);
  await page.evaluate(() => navigator.serviceWorker.register('./webgal-serviceworker.js'));
  await page.waitForFunction(() => navigator.serviceWorker.controller !== null);
  await page.evaluate(async modules => {
    for (const name of modules) {
      const url = './assets/' + name;
      if (!(await fetch(url)).ok || !(await caches.match(url))) {
        throw new Error('The previous module did not enter the Service Worker cache: ' + name);
      }
    }
    await fetch('./publish-game');
  }, previousModules);

  await start(releaseUrl.href);
  const startSlot = page.locator('#slot-machine-layer [data-slot-option="slot"]');
  await advanceTo(() => startSlot.isVisible());
  await tap(startSlot);
  await tap(page.locator('#slot-machine-layer').getByRole('button', { name: '停下转轮' }));
  await page.waitForFunction(() => window.inspectWebGAL().state.GameVar.slotDay === 1);
  assert.equal((await state()).scene, 'W_plan.txt');
  assert.ok(await page.evaluate(async () => (await caches.keys()).includes('webgal-build-assets-v5')));

  await page.evaluate(async () => {
    await fetch('./publish-worker');
    await (await navigator.serviceWorker.ready).update();
  });
  await page.waitForFunction(async () => !(await caches.keys()).includes('webgal-build-assets-v5'));
};

async function checkExamEnding({ name, page, start, state, advanceTo, screenshot, tap }) {
  const matrix = name.startsWith('ending-route-');
  const route = matrix ? endingMatrix.indexOf(name) : name === 'ending-early' ? 6 : 11;
  const album = endingAlbums[route];
  const still = 'L_S_08_' + String(route).padStart(3, '0') + '.txt';
  if (matrix) {
    await page.route('**/game/scene/' + still, async route => {
      const original = await route.fetch();
      const text = (await original.text()).replace(/^wait:\d+;/m, 'wait:120;');
      await route.fulfill({ response: original, body: text });
    });
  }
  await start();
  await advanceTo(current => current.scene === still, 160);
  await page.waitForFunction(index => window.inspectWebGAL().state.bgName.endsWith('/al' + index + '.jpg'), album);
  if (!matrix) {
    await page.waitForTimeout(900);
    await screenshot('album');
  }
  const staff = page.locator('#ending-credits');
  await staff.waitFor({ timeout: 65000 });
  await staff.locator('img').first().waitFor();
  assert.equal((await state()).vars.endingRoute, route);
  if (name === 'ending-rollover') {
    const { vars } = await state();
    assert.deepEqual([vars.mo, vars.dy, vars.dn], [16, 1, 365]);
  }
  const hasEnding = ([index, art]) => {
    const user = window.inspectWebGAL().user.userData;
    return user.globalGameVar['endingSeen' + index] === 1 &&
      user.appreciationData.cg.some(item => item.url.endsWith('/al' + art + '.jpg'));
  };
  assert.ok(await page.evaluate(hasEnding, [route, album]));
  if (!matrix) await screenshot('staff');
  await tap(staff.getByRole('button', { name: '返回标题' }));
  await page.getByText('开始游戏', { exact: true }).first().waitFor();
  if (name === 'ending-early') {
    await page.reload();
    await tap(page.getByRole('button', { name: '跳过片头' }));
    await page.waitForFunction(hasEnding, [route, album]);
  }
}

checks['ending-early'] = checkExamEnding;
checks['ending-late'] = checkExamEnding;
checks['ending-rollover'] = checkExamEnding;
for (const [index, name] of endingMatrix.entries()) {
  const base = index === 6 ? entries['ending-early'] : entries['ending-late'];
  const vars = { p0: index < 9 ? 501 : 0, ...endingInputs[index] };
  const overrides = Object.entries(vars).map(([key, value]) => `setVar:${key}=${value};`).join('\n');
  entries[name] = base.replace('changeScene:D_next.txt;', overrides + '\nchangeScene:D_next.txt;');
  checks[name] = checkExamEnding;
}
checks['ending-main'] = async ({ page, start, state, advanceTo, tap, screenshot }) => {
  await start();
  const movie = page.locator('video[src*="movie_0935.mp4"]');
  await advanceTo(() => movie.isVisible(), 520);
  await page.waitForFunction(() => {
    const current = document.querySelector('video[src*="movie_0935.mp4"]');
    return current && current.currentTime > 0 && !current.muted
      && current.videoWidth === 2400 && current.videoHeight === 1080;
  });
  await screenshot('movie');
  // Let the media element deliver its own ended event. The local preview
  // server does not support seeking to unbuffered ranges.
  await movie.evaluate(video => { video.playbackRate = 8; });
  const staff = page.locator('#ending-credits');
  await staff.waitFor({ timeout: 45000 });
  await staff.locator('img').first().waitFor();
  assert.equal((await state()).vars.endingRoute, 15);
  await tap(staff.getByRole('button', { name: '返回标题' }));
  await page.getByText('开始游戏', { exact: true }).first().waitFor();
};

async function serveLegacyScene(page, file, edit = text => text) {
  let legacy = true;
  if (file) {
    const oldScene = edit(execFileSync('git', ['show', '1bf4599:port/webgal/game/scene/' + file], {
      cwd: fileURLToPath(new URL('../../', import.meta.url)), encoding: 'utf8',
    }));
    await page.route('**/game/scene/' + file, route =>
      legacy ? route.fulfill({ contentType: 'text/plain; charset=utf-8', body: oldScene }) : route.continue());
  }
  await page.route('**/assets/chobits.entry.js', async route => {
    if (!legacy) return route.continue();
    // Reproduce an unversioned save using the original scene and the
    // engine's real save path. Keep the read-only probes for assertions.
    const response = await route.fetch();
    const source = (await response.text()).replaceAll('chobitsSaveVersion: SAVE_VERSION, ', '');
    await route.fulfill({ response, body: source });
  });
  return () => { legacy = false; };
}

async function continueLegacySave(page, tap, upgrade) {
  await tap(page.getByText('快速存档', { exact: true }));
  await page.waitForFunction(() => {
    const probe = window.inspectWebGAL();
    const save = probe.user.saveData.quickSaveData;
    return save?.sceneData.sceneUrl === probe.sceneUrl &&
      save.sceneData.chobitsSaveVersion === undefined;
  });
  upgrade();
  await page.reload();
  await tap(page.getByRole('button', { name: '跳过片头' }));
  await tap(page.getByText('继续游戏', { exact: true }).first());
}

async function checkLegacySlot({ name, page, state, tap, target, start, advanceTo }) {
  const savedDay = name === 'legacy-slot-paid' ? 7 : 3;
  const upgrade = await serveLegacyScene(page, 'W_plan.txt',
    text => text.replace('setVar:rnd=random(0,3);', 'setVar:rnd=2;'));
  await start();
  const board = page.locator('#slot-machine-layer');
  const startSlot = board.locator('[data-slot-option="slot"]');
  const stop = board.getByRole('button', { name: '停下转轮' });
  await advanceTo(() => startSlot.isVisible());
  await tap(startSlot);
  for (let day = 1; day <= savedDay; day++) {
    await advanceTo(() => stop.isVisible());
    await tap(stop);
    assert.equal((await state()).vars.slotDay, day);
  }
  if (savedDay === 7) {
    await advanceTo(current => current.text.startsWith('转轮结算：'));
  }
  const previous = (await state()).vars;
  await continueLegacySave(page, tap, upgrade);
  await board.waitFor();
  const restored = (await state()).vars;
  assert.equal(restored.slotDay, savedDay);
  assert.equal(restored.m0, previous.m0);
  for (let index = 0; index < savedDay; index++) assert.equal(restored['a' + index], 1);
  for (let day = savedDay; day < 7; day++) await tap(stop);
  const settled = (await state()).vars.m0;
  await tap(board.getByRole('button', { name: '确认日程' }));
  await page.waitForFunction(() => !window.inspectWebGAL().sceneUrl.endsWith('W_plan.txt'));
  assert.equal((await state()).vars.m0, settled);
  assert.equal((await state()).vars.wk, 1);
}

for (const name of ['legacy-slot-mid', 'legacy-slot-paid']) {
  entries[name] = entries.slot;
  checks[name] = checkLegacySlot;
}

entries['legacy-room'] = entries.room;
checks['legacy-room'] = async ({ page, state, tap, target, start, advanceTo }) => {
  const upgrade = await serveLegacyScene(page, 'D_room.txt');
  await start();
  await advanceTo(() => target('touch').isVisible());
  await tap(target('touch'));
  const head = page.locator('.touch-hotspot[data-part-id="head"]');
  await advanceTo(() => head.isVisible());
  await tap(head);
  await page.waitForFunction(() => {
    const actual = window.inspectWebGAL();
    return actual.sceneUrl.includes('L_S_05_') && actual.sentence > 1 &&
      actual.state.GameVar.p8 === 1 && actual.state.showText !== '手指要点哪里？';
  });
  const saved = await state();
  assert.ok(saved.stack.length);
  await continueLegacySave(page, tap, upgrade);
  await page.waitForFunction(scene => window.inspectWebGAL().sceneUrl.endsWith(scene), saved.scene);
  await advanceTo(() => head.isVisible());
  assert.equal((await state()).vars.p8, 1);
  assert.deepEqual((await state()).stack, []);
  await tap(page.getByRole('button', { name: '返回房间' }));
  await advanceTo(() => page.locator('.room-top-toolbar').isVisible());
};

entries['legacy-wake'] = entries.wake;
checks['legacy-wake'] = async ({ page, state, tap, start, advanceTo }) => {
  const upgrade = await serveLegacyScene(page);
  await start();
  const face = page.locator('.touch-hotspot[data-part-id="wake_face"]');
  await face.waitFor();
  await tap(face);
  await advanceTo(current => current.scene === 'L_S_01_0401_16A.txt' &&
    current.vars.c0 === 1 && current.text.includes('本须和秀树'));
  await continueLegacySave(page, tap, upgrade);
  await page.waitForFunction(() => window.inspectWebGAL().sceneUrl.endsWith('L_S_01_0401_16A.txt'));
  await advanceTo(() => face.isVisible());
  assert.equal((await state()).vars.c0, 1);
  assert.deepEqual((await state()).stack, []);
};

checks['calendar-full'] = async ({ page, start, state, tap }) => {
  await start();
  page.on('console', message => {
    if (message.text().startsWith('Calendar month ')) console.log(message.text());
  });
  const result = await page.evaluate(async () => {
    const { chooseInteraction, readInteraction } = await import('./interaction-runtime.js');
    const days = new Map();
    const visits = new Map();
    const wait = () => new Promise(resolve => setTimeout(resolve, 12));
    let previous = '';
    let repeats = 0;
    let lastMonth = 3;
    let lastMenu;
    for (let step = 0; step < 26000; step++) {
      const progress = window.inspectWebGAL();
      const vars = progress.state.GameVar;
      const file = progress.sceneUrl.split('/').pop();
      if (vars.mo >= 4 && vars.dy >= 1 && progress.sceneUrl.includes('scene/')) {
        days.set(vars.dn, [vars.mo, vars.dy, vars.wd]);
        if (vars.mo > lastMonth) {
          lastMonth = vars.mo;
          console.log('Calendar month ' + lastMonth + ', step ' + step);
        }
      }
      if (file === 'D_credits.txt' && !document.querySelector('#ending-credits').hidden) {
        return { dates: [...days], checked: step, ending: vars.endingRoute };
      }
      const position = file + ':' + progress.sentence + ':' + vars.dn;
      repeats = position === previous ? repeats + 1 : 0;
      previous = position;
      if (repeats > 5200) throw new Error('Calendar stalled at ' + position + ' ' + progress.state.showText);

      const { menu, options } = readInteraction();
      if (menu && menu !== lastMenu) {
        const available = options.filter(option => option.enabled);
        const preferred = ['end', 'click_switch', 'home', 'commit_week', 'same', 'manual']
          .find(target => available.some(option => option.id === target));
        const attempt = visits.get(position) ?? 0;
        const option = preferred ?? available[attempt % available.length]?.id;
        if (option && chooseInteraction(menu, option)) {
          lastMenu = menu;
          visits.set(position, attempt + 1);
        }
      } else if (!menu) {
        document.getElementById('FullScreenClick')?.click();
      }
      await wait();
    }
    throw new Error('Calendar budget exhausted at ' + previous);
  });
  assert.equal(result.ending, 11);
  const dates = result.dates.sort((a, b) => a[0] - b[0]);
  const last = dates.at(-1);
  assert.equal(dates.length, last[0] + 1);
  assert.deepEqual(last[1].slice(0, 2), [14, 22]);
  const startDate = new Date(Date.UTC(2002, 3, 1));
  for (const [offset, [month, day, weekday]] of dates) {
    const expected = new Date(startDate.getTime() + offset * 86400000);
    const monthNumber = expected.getUTCMonth() + 1 + (expected.getUTCFullYear() > 2002 ? 12 : 0);
    assert.deepEqual([month, day, weekday], [monthNumber, expected.getUTCDate(), offset % 7]);
  }
  console.log('Calendar reached ' + dates.length + ' dates in ' + result.checked + ' operations.');
  await tap(page.locator('#ending-credits').getByRole('button', { name: '返回标题' }));
  await page.getByText('开始游戏', { exact: true }).first().waitFor();
};

try {
  base = process.env.WEBGAL_URL ?? await startServer();
  browser = await chromium.launch({
    ...(process.env.WEBGAL_CHROME
      ? { executablePath: process.env.WEBGAL_CHROME }
      : { channel: 'chrome' }),
    args: [suite.includes('calendar-full') ? '--autoplay-policy=no-user-gesture-required'
      : '--autoplay-policy=user-gesture-required'],
  });
  for (const name of suite) {
    assert.ok(checks[name], 'Unknown test: ' + name);
    await test(name, checks[name]);
  }
} finally {
  await browser?.close();
  server?.kill();
}
