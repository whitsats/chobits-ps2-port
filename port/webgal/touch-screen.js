// PS2 (SLPM-65255) interactive UI layers for wake exploration (S_01_0401_00)
// and the unified daily room (D_room.txt: panorama + full-body A000/A003 Chi +
// furniture hotspots + collapsible 8-icon PS2 menu + date/weather + piggy bank).
import {
  chooseInteraction,
  figureBox,
  observeInteraction,
  readInteraction,
  waitForFigure,
} from './interaction-runtime.js';
import { playUiSe } from './chobits-sfx.js';

const ROOT_W = 2560;
const ROOT_H = 1440;
const STAGE_X = 320;
const STAGE_SCALE = 3;

// Exact PS2 hit_data$787 (0x002dee20) circles over 640x240 4:3 stage
const WAKE_PARTS = [
  ['wake_face', '观察脸庞', 'click_face', 0.091, 0.408, 0.20, 0.30],
  ['wake_chest', '查看绷带', 'click_chest', 0.3125, 0.350, 0.16, 0.22],
  ['wake_switch', '检查电源开关', 'click_switch', 0.5375, 0.408, 0.12, 0.16],
];

// Accurate per-pose normalized hit regions over the 494x512 A000/A003 room Chi sprites
const CHI_STAND_PARTS = [
  ['ears_l', '耳部', 'hub_touch0', 0.39, 0.135, 0.10, 0.085, 'emot_question.png'],
  ['ears_r', '耳部', 'hub_touch0', 0.58, 0.135, 0.10, 0.085, 'emot_question.png'],
  ['head', '头部', 'hub_touch1', 0.485, 0.08, 0.17, 0.10, 'emot_heart.png'],
  ['ribbon', '发带', 'hub_touch3', 0.555, 0.195, 0.11, 0.085, 'emot_music.png'],
  ['body', '身体', 'hub_touch2', 0.485, 0.44, 0.25, 0.36, 'emot_exclaim.png'],
];

const CHI_SIDE_PARTS = [
  ['ears_l', '耳部', 'hub_touch0', 0.44, 0.145, 0.105, 0.085, 'emot_question.png'],
  ['head', '头部', 'hub_touch1', 0.47, 0.09, 0.165, 0.10, 'emot_heart.png'],
  ['ribbon', '发带', 'hub_touch3', 0.485, 0.192, 0.11, 0.08, 'emot_music.png'],
  ['body', '身体', 'hub_touch2', 0.425, 0.46, 0.22, 0.38, 'emot_exclaim.png'],
];

const CHI_GESTURE_PARTS = [
  ['ears_l', '耳部', 'hub_touch0', 0.375, 0.135, 0.10, 0.085, 'emot_question.png'],
  ['ears_r', '耳部', 'hub_touch0', 0.565, 0.135, 0.10, 0.085, 'emot_question.png'],
  ['head', '头部', 'hub_touch1', 0.475, 0.08, 0.17, 0.10, 'emot_heart.png'],
  ['ribbon', '发带', 'hub_touch3', 0.545, 0.195, 0.11, 0.085, 'emot_music.png'],
  ['body', '身体', 'hub_touch2', 0.48, 0.44, 0.26, 0.36, 'emot_exclaim.png'],
];

const CHI_SIT_PARTS = [
  ['ears_l', '耳部', 'hub_touch0', 0.43, 0.535, 0.10, 0.08, 'emot_question.png'],
  ['ears_r', '耳部', 'hub_touch0', 0.62, 0.535, 0.10, 0.08, 'emot_question.png'],
  ['head', '头部', 'hub_touch1', 0.525, 0.485, 0.16, 0.10, 'emot_heart.png'],
  ['ribbon', '发带', 'hub_touch3', 0.58, 0.585, 0.11, 0.08, 'emot_music.png'],
  ['body', '身体', 'hub_touch2', 0.52, 0.74, 0.28, 0.24, 'emot_exclaim.png'],
];

const CHI_SIT_SHY_PARTS = [
  ['ears_l', '耳部', 'hub_touch0', 0.39, 0.54, 0.10, 0.08, 'emot_question.png'],
  ['ears_r', '耳部', 'hub_touch0', 0.575, 0.54, 0.10, 0.08, 'emot_question.png'],
  ['head', '头部', 'hub_touch1', 0.48, 0.485, 0.16, 0.10, 'emot_heart.png'],
  ['ribbon', '发带', 'hub_touch3', 0.535, 0.59, 0.11, 0.08, 'emot_music.png'],
  ['body', '身体', 'hub_touch2', 0.48, 0.74, 0.28, 0.24, 'emot_exclaim.png'],
];

const CHI_TOUCH_PARTS = CHI_STAND_PARTS;
const CHI_PARTS_BY_POSE = {
  'chi_stand.png': CHI_STAND_PARTS,
  'chi_side.png': CHI_SIDE_PARTS,
  'chi_gesture.png': CHI_GESTURE_PARTS,
  'chi_sit.png': CHI_SIT_PARTS,
  'chi_sit_shy.png': CHI_SIT_SHY_PARTS,
};

// Exact PS2 str_pull_down_menu order (0..7 -> 901..907, 900)
const PS2_ICONS = [
  { id: 901, label: '点心 / 料理', sprite: 'icon_0.png' },
  { id: 902, label: '书籍阅读', sprite: 'icon_1.png' },
  { id: 903, label: '录像带', sprite: 'icon_2.png' },
  { id: 904, label: '购入物品', sprite: 'icon_3.png' },
  { id: 905, label: '服装换装', sprite: 'icon_4.png' },
  { id: 906, label: '日用品', sprite: 'icon_5.png' },
  { id: 907, label: '贵重物品', sprite: 'icon_6.png' },
  { id: 900, label: '系统与参数', sprite: 'icon_7.png' },
];

const AREA_PAN_LABELS = {
  1: { title: '玄关 / 厨房', prev: null, next: 2, nextLabel: '客厅 ›' },
  2: { title: '客厅 / 电视', prev: 1, prevLabel: '‹ 厨房', next: 3, nextLabel: '窗边 ›' },
  3: { title: '窗边 / 书桌', prev: 2, prevLabel: '‹ 客厅', next: null },
};

let layer;
let wakeMask;
let wakeMaskLoad;
let roomHitData = null;
let iconMenuData = null;
let lastClickMeta = null;
let orbEl = null;
let wakeRenderSeq = 0;
let wasWakeHot = false;

function ensureLayer() {
  const root = document.querySelector('#root');
  if (!root) return null;
  if (!layer || !layer.isConnected) {
    layer = document.createElement('div');
    layer.id = 'touch-screen-layer';
    layer.setAttribute('aria-label', '交互画面');
    root.append(layer);
  }
  return layer;
}

function setBodyFlags(flags) {
  const all = ['wake-active', 'room-hub-active', 'touch-sub-active'];
  for (const cls of all) {
    const active = Boolean(flags[cls]);
    document.documentElement.classList.toggle(cls, active);
    document.body?.classList.toggle(cls, active);
  }
  const anyOther =
    document.documentElement.classList.contains('slot-machine-active') ||
    document.documentElement.classList.contains('map-screen-active') ||
    document.documentElement.classList.contains('shop-screen-active');
  const hideChrome = Boolean(flags['wake-active'] || flags['room-hub-active'] || anyOther);
  document.documentElement.classList.toggle('chobits-hide-textbox', hideChrome);
  document.body?.classList.toggle('chobits-hide-textbox', hideChrome);
}

function pulse(x, y) {
  const ring = document.createElement('span');
  ring.className = 'touch-pulse';
  ring.style.left = `${x}px`;
  ring.style.top = `${y}px`;
  document.body.append(ring);
  ring.addEventListener('animationend', () => ring.remove());
}

function ensureWakeOrb() {
  if (!orbEl || !orbEl.isConnected) {
    orbEl = document.createElement('img');
    orbEl.className = 'touch-wake-orb';
    orbEl.src = './game/ui/cursor_orb.png';
    orbEl.alt = '';
    orbEl.draggable = false;
    document.body.append(orbEl);
  }
  return orbEl;
}

function hideWakeOrb() {
  if (orbEl) orbEl.classList.remove('visible', 'hot');
}

function loadWakeMask() {
  if (wakeMaskLoad) return;
  const image = new Image();
  image.src = './game/figure/chr068.png';
  wakeMaskLoad = image.decode().then(() => {
    const canvas = document.createElement('canvas');
    canvas.width = image.naturalWidth;
    canvas.height = image.naturalHeight;
    const context = canvas.getContext('2d');
    context.drawImage(image, 0, 0);
    wakeMask = context.getImageData(0, 0, canvas.width, canvas.height);
  }).catch((error) => console.warn('Wake figure mask could not be read', error));
}

function hitPoint(element, event) {
  const rect = element.getBoundingClientRect();
  return {
    x: (event.clientX - rect.left) * ROOT_W / Math.max(1, rect.width),
    y: (event.clientY - rect.top) * ROOT_H / Math.max(1, rect.height),
  };
}

function opaque(plane, { x, y }) {
  if (!plane || !wakeMask || plane.offsetWidth <= 0 || plane.offsetHeight <= 0) return true;
  const sx = Math.floor((x - plane.offsetLeft) * wakeMask.width / plane.offsetWidth);
  const sy = Math.floor((y - plane.offsetTop) * wakeMask.height / plane.offsetHeight);
  return sx >= 0 && sy >= 0 && sx < wakeMask.width && sy < wakeMask.height &&
    wakeMask.data[(sy * wakeMask.width + sx) * 4 + 3] > 0;
}

function spawnEmotionBubble(stageEl, leftPx, topPx, spriteName) {
  const old = stageEl.querySelector('.room-emotion-bubble');
  if (old) old.remove();
  const img = document.createElement('img');
  img.className = 'room-emotion-bubble';
  img.src = `./game/ui/${spriteName}`;
  img.alt = '';
  img.style.left = `${leftPx}px`;
  img.style.top = `${topPx}px`;
  stageEl.append(img);
  img.addEventListener('animationend', () => img.remove());
}

function renderWake(host, menu) {
  const seq = ++wakeRenderSeq;
  host.className = 'wake';
  host.replaceChildren();
  setBodyFlags({ 'wake-active': true });
  loadWakeMask();
  const orb = ensureWakeOrb();

  const plane = document.createElement('div');
  plane.className = 'touch-plane wake-hit-plane ready';
  plane.style.left = `${STAGE_X}px`;
  plane.style.top = '0px';
  plane.style.width = `${1920}px`;
  plane.style.height = `${ROOT_H}px`;
  const buttons = WAKE_PARTS.map(([id, label, optionId, left, top, width, height]) => {
    const el = document.createElement('button');
    el.type = 'button';
    el.className = 'touch-wake-zone touch-hotspot';
    el.dataset.part = id;
    el.dataset.partId = id;
    el.setAttribute('aria-label', label);
    el.style.left = `${(left - width / 2) * 100}%`;
    el.style.top = `${(top - height / 2) * 100}%`;
    el.style.width = `${width * 100}%`;
    el.style.height = `${height * 100}%`;
    el.addEventListener('pointerenter', () => {
      el.classList.add('is-hot');
      orb.classList.add('hot');
    });
    el.addEventListener('pointerleave', () => {
      el.classList.remove('is-hot');
      orb.classList.remove('hot');
    });
    el.addEventListener('click', (event) => {
      event.stopPropagation();
      const point = hitPoint(host, event);
      if (plane && wakeMask && !opaque(plane, point)) return;
      playUiSe('touch');
      pulse(event.clientX, event.clientY);
      chooseInteraction(menu, optionId);
    });
    plane.append(el);
    return el;
  });
  host.append(plane);

  host.onpointermove = (event) => {
    orb.style.left = `${event.clientX}px`;
    orb.style.top = `${event.clientY}px`;
    const pt = hitPoint(host, event);
    const overBody = !wakeMask || opaque(plane, pt);
    orb.classList.add('visible');
    const isHot = overBody && Boolean(event.target?.classList?.contains('touch-wake-zone'));
    orb.classList.toggle('hot', isHot);
    if (isHot && !wasWakeHot) playUiSe('orb', 140);
    wasWakeHot = isHot;
  };
  host.onpointerleave = () => { wasWakeHot = false; hideWakeOrb(); };
  host.onclick = (event) => {
    const pt = hitPoint(host, event);
    if (wakeMask && opaque(plane, pt) && chooseInteraction(menu, 'click_other')) {
      playUiSe('touch');
      pulse(event.clientX, event.clientY);
    }
  };

  waitForFigure().then(() => {
    if (seq !== wakeRenderSeq || !plane.isConnected) return;
    const box = figureBox();
    if (box && box.width > 100 && box.height > 100) {
      plane.style.left = `${box.left}px`;
      plane.style.top = `${box.top}px`;
      plane.style.width = `${box.width}px`;
      plane.style.height = `${box.height}px`;
    }
    if (buttons.length) plane.classList.add('ready');
  });
}

function chiLayoutForArea(area, tc) {
  const sitting = tc >= 2 || area === 3;
  const pose = area === 1
    ? (tc >= 2 ? 'chi_sit.png' : 'chi_side.png')
    : area === 3
      ? (tc >= 2 ? 'chi_sit_shy.png' : 'chi_sit.png')
      : (tc >= 2 ? 'chi_sit.png' : (tc === 1 ? 'chi_gesture.png' : 'chi_stand.png'));
  const dims = sitting
    ? { width: 1180, height: 1224, top: 186 }
    : { width: 1260, height: 1306, top: 148 };
  const left = area === 1
    ? (sitting ? 950 : 915)
    : area === 3
      ? 1010
      : (sitting ? 490 : 460);
  return {
    pose,
    left,
    ...dims,
    parts: CHI_PARTS_BY_POSE[pose] || CHI_STAND_PARTS,
  };
}

function buildPullDownPanel(menu, options, vars, openIcon) {
  const menuCfg = iconMenuData?.menus?.find((m) => Number(m.id) === openIcon);
  if (!menuCfg) return null;

  const panel = document.createElement('section');
  panel.className = 'room-pdm-panel';
  panel.setAttribute('aria-label', menuCfg.title);
  panel.addEventListener('click', (event) => event.stopPropagation());

  const head = document.createElement('div');
  head.className = 'room-pdm-head';
  const title = document.createElement('h3');
  title.className = 'room-pdm-head__title';
  title.textContent = menuCfg.title;

  const items = menuCfg.items || [];
  const ownedItems = [];
  const lockedItems = [];
  for (const item of items) {
    const hasFlag = Number(vars[`f${item.flag}`] ?? 0) > 0;
    const hasCount = openIcon !== 901 && item.item != null && Number(vars[`it${item.item}`] ?? 0) > 0;
    if (hasFlag || hasCount) ownedItems.push(item);
    else lockedItems.push(item);
  }

  const headRight = document.createElement('div');
  headRight.style.display = 'flex';
  headRight.style.alignItems = 'center';
  headRight.style.gap = '10px';
  if (items.length > 0) {
    const count = document.createElement('span');
    count.className = 'room-pdm-head__count';
    count.textContent = `已收集 ${ownedItems.length} / ${items.length}`;
    headRight.append(count);
  }

  const closeBtn = document.createElement('button');
  closeBtn.type = 'button';
  closeBtn.className = 'room-pdm-close';
  closeBtn.textContent = '关闭';
  closeBtn.addEventListener('click', (event) => {
    event.stopPropagation();
    if (options.some((o) => o.id === 'hub_close_icon')) {
      chooseInteraction(menu, 'hub_close_icon');
    }
  });
  headRight.append(closeBtn);
  head.append(title, headRight);

  const caption = document.createElement('div');
  caption.className = 'room-pdm-caption';
  caption.textContent = menuCfg.caption;

  const body = document.createElement('div');
  body.className = 'room-pdm-body';

  if (openIcon === 900) {
    const wdn = vars.wdn ?? '一';
    const hasMinoruMap = Number(vars.f247 ?? 0) > 0;
    const isOutingAct = Number(vars.act ?? 0) === 4 || Number(vars.act ?? 0) === 5;
    const guide = document.createElement('div');
    guide.className = 'room-pdm-empty-notice';
    guide.innerHTML =
      `<strong>外出与地图开启方式：</strong><br>`
      + `1. <b>去稔家的地图</b>：4月3日剧情入手后，点击「贵重物品」（第7个图标）即可使用${hasMinoruMap ? '（当前已持有）' : '（当前尚未获得）'}。<br>`
      + `2. <b>全城地点外出地图</b>：周日（当前周${wdn}）夜晚在日程安排表中选择「外出溜达」后自动进入 26 处城镇地图选择画面${isOutingAct ? '（当前处于外出行程）' : ''}。<br>`
      + `3. 存档 / 读档 / 设置 / 回想可直接使用底部 WebGAL 控制栏。`;
    body.append(guide);

    const sysList = document.createElement('div');
    sysList.className = 'room-pdm-list';
    if (options.some((o) => o.id === 'stat')) {
      const statBtn = document.createElement('button');
      statBtn.type = 'button';
      statBtn.className = 'room-pdm-item';
      statBtn.innerHTML = '<span>查看角色状态与参数</span><span class="room-pdm-item__badge">状态</span>';
      statBtn.addEventListener('click', (event) => {
        event.stopPropagation();
        if (typeof window.openChobitsStatus === 'function') {
          window.openChobitsStatus();
        } else {
          chooseInteraction(menu, 'stat');
        }
      });
      sysList.append(statBtn);
    }
    if (options.some((o) => o.id === 'end')) {
      const endBtn = document.createElement('button');
      endBtn.type = 'button';
      endBtn.className = 'room-pdm-item';
      endBtn.innerHTML = '<span>结束当前时段并推进时间</span><span class="room-pdm-item__badge">推进</span>';
      endBtn.addEventListener('click', (event) => {
        event.stopPropagation();
        playUiSe('commit');
        chooseInteraction(menu, 'end');
      });
      sysList.append(endBtn);
    }
    body.append(sysList);
    panel.append(head, caption, body);
    return panel;
  }

  if (ownedItems.length === 0) {
    const emptyNotice = document.createElement('div');
    emptyNotice.className = 'room-pdm-empty-notice';
    emptyNotice.textContent = `当前尚未收集到此分类的可用条目。${menuCfg.emptyHint}`;
    body.append(emptyNotice);
  } else {
    const ownedLabel = document.createElement('div');
    ownedLabel.className = 'room-pdm-section-label';
    ownedLabel.textContent = `可用 / 已持有 (${ownedItems.length})`;
    body.append(ownedLabel);

    const ownedList = document.createElement('div');
    ownedList.className = 'room-pdm-list';
    for (const item of ownedItems) {
      const optId = item.scene ? `hub_use_${item.scene}` : '';
      const usable = Boolean(optId && options.some((o) => o.id === optId));
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'room-pdm-item';
      btn.disabled = !usable;
      btn.innerHTML = `<span>${item.zh}</span><span class="room-pdm-item__badge">${usable ? '使用 / 查看' : '已持有'}</span>`;
      if (usable) {
        btn.addEventListener('click', (event) => {
          event.stopPropagation();
          playUiSe('confirm');
          chooseInteraction(menu, optId);
        });
      }
      ownedList.append(btn);
    }
    body.append(ownedList);
  }

  if (lockedItems.length > 0) {
    const lockedLabel = document.createElement('div');
    lockedLabel.className = 'room-pdm-section-label';
    lockedLabel.textContent = `未收集图鉴 (${lockedItems.length})`;
    body.append(lockedLabel);

    const lockedList = document.createElement('div');
    lockedList.className = 'room-pdm-list';
    for (const item of lockedItems) {
      const rowBtn = document.createElement('button');
      rowBtn.type = 'button';
      rowBtn.className = 'room-pdm-item is-locked';
      rowBtn.disabled = true;
      rowBtn.innerHTML = `<span>${item.zh}</span><span class="room-pdm-item__badge">未获得</span>`;
      lockedList.append(rowBtn);
    }
    body.append(lockedList);
  }

  panel.append(head, caption, body);
  return panel;
}

function renderUnifiedRoom(host, menu, options, vars) {
  hideWakeOrb();
  host.className = 'room';
  host.onpointermove = null;
  host.onpointerleave = null;
  host.onclick = null;
  setBodyFlags({ 'room-hub-active': true });

  const area = Math.max(1, Math.min(3, Number(vars.roomHotspotArea ?? 2) || 2));
  const tc = Math.max(0, Math.min(2, Number(vars.tc ?? 0)));
  const frag = document.createDocumentFragment();

  // 1. 4:3 Stage hosting full-body room Chi & mainroom_hit_data furniture hotspots
  const stage = document.createElement('div');
  stage.className = 'room-stage';

  const chiCfg = chiLayoutForArea(area, tc);
  const chiWrap = document.createElement('div');
  chiWrap.className = 'room-chi-wrap';
  chiWrap.style.left = `${chiCfg.left - STAGE_X}px`;
  chiWrap.style.top = `${chiCfg.top}px`;
  chiWrap.style.width = `${chiCfg.width}px`;
  chiWrap.style.height = `${chiCfg.height}px`;

  const chiImg = document.createElement('img');
  chiImg.className = 'room-chi-sprite';
  chiImg.src = `./game/ui/chi/${chiCfg.pose}`;
  chiImg.alt = '小唧';
  chiWrap.append(chiImg);

  for (const [key, label, optId, cx, cy, w, h, emot] of chiCfg.parts) {
    const partBtn = document.createElement('button');
    partBtn.type = 'button';
    partBtn.className = 'room-part touch-hotspot';
    partBtn.dataset.part = key;
    partBtn.dataset.partId = key;
    partBtn.setAttribute('aria-label', `触摸${label}`);
    partBtn.style.left = `${(cx - w / 2) * 100}%`;
    partBtn.style.top = `${(cy - h / 2) * 100}%`;
    partBtn.style.width = `${w * 100}%`;
    partBtn.style.height = `${h * 100}%`;
    const tip = document.createElement('span');
    tip.className = 'room-part__tip';
    tip.textContent = label;
    partBtn.append(tip);

    partBtn.addEventListener('pointerenter', () => {
      if (tc < 2 && area === 2) chiImg.src = './game/ui/chi/chi_wave.png';
    });
    partBtn.addEventListener('pointerleave', () => {
      chiImg.src = `./game/ui/chi/${chiCfg.pose}`;
    });
    partBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      if (tc < 2 && area === 2) chiImg.src = './game/ui/chi/chi_happy.png';
      playUiSe('touch');
      spawnEmotionBubble(
        stage,
        (chiCfg.left - STAGE_X) + chiCfg.width * cx,
        chiCfg.top + chiCfg.height * cy - 70,
        emot,
      );
      pulse(event.clientX, event.clientY);
      chooseInteraction(menu, optId);
    });
    chiWrap.append(partBtn);
  }
  stage.append(chiWrap);

  const stageW = roomHitData?.stage?.[0] || 640;
  const stageH = roomHitData?.stage?.[1] || 240;
  const sx = 1920 / stageW;
  const sy = ROOT_H / stageH;
  const areaHits = roomHitData?.areas?.find((item) => item.area === area)?.objects || [];
  for (const obj of areaHits) {
    const optionId = `rh${area - 1}_${obj.slot - 1}`;
    if (!options.some((o) => o.id === optionId)) continue;
    const isCircle = obj.shape === 'circle';
    const rawW = (isCircle ? obj.w * 2 : obj.w) * sx;
    const rawH = (isCircle ? obj.h * 2 : obj.h) * sy;
    const cx = (obj.x + stageW / 2) * sx + (isCircle ? 0 : rawW / 2);
    const cy = (obj.y + stageH / 2) * sy + (isCircle ? 0 : rawH / 2);
    const finalW = Math.max(rawW, 76);
    const finalH = Math.max(rawH, 64);
    const left = cx - finalW / 2;
    const top = cy - finalH / 2;

    const hitBtn = document.createElement('button');
    hitBtn.type = 'button';
    hitBtn.className = `room-hotspot${isCircle ? ' room-hotspot--circle' : ''}`;
    hitBtn.dataset.slot = String(obj.slot);
    hitBtn.dataset.scenario = obj.scenario;
    hitBtn.setAttribute('aria-label', obj.name);
    hitBtn.style.left = `${left}px`;
    hitBtn.style.top = `${top}px`;
    hitBtn.style.width = `${finalW}px`;
    hitBtn.style.height = `${finalH}px`;

    const tip = document.createElement('span');
    tip.className = 'room-hotspot__tip';
    tip.textContent = obj.name;
    hitBtn.append(tip);

    hitBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      playUiSe('hotspot');
      const found = chooseInteraction(menu, optionId);
      lastClickMeta = { slot: obj.slot, found, options: options.map((o) => o.text) };
    });
    stage.append(hitBtn);
  }
  frag.append(stage);

  // 2. Room panorama arrows (Area 1 <-> Area 2 <-> Area 3)
  const panMeta = AREA_PAN_LABELS[area];
  if (panMeta.prev) {
    const prevBtn = document.createElement('button');
    prevBtn.type = 'button';
    prevBtn.className = 'room-pan-btn room-pan-btn--prev';
    prevBtn.setAttribute('aria-label', `切换到区域 ${panMeta.prev}`);
    prevBtn.innerHTML = `<span>‹</span><span class="room-pan-btn__label">${panMeta.prevLabel.replace('‹ ', '')}</span>`;
    prevBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      playUiSe('switch');
      chooseInteraction(menu, `go_area${panMeta.prev}`);
    });
    frag.append(prevBtn);
  }
  if (panMeta.next) {
    const nextBtn = document.createElement('button');
    nextBtn.type = 'button';
    nextBtn.className = 'room-pan-btn room-pan-btn--next';
    nextBtn.setAttribute('aria-label', `切换到区域 ${panMeta.next}`);
    nextBtn.innerHTML = `<span class="room-pan-btn__label">${panMeta.nextLabel.replace(' ›', '')}</span><span>›</span>`;
    nextBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      playUiSe('switch');
      chooseInteraction(menu, `go_area${panMeta.next}`);
    });
    frag.append(nextBtn);
  }

  // 3. Top-left PS2 8-icon toolbar + Pull-Down Submenu (str_pull_down_menu)
  const openIcon = Number(vars.openIcon ?? 0);
  if (openIcon > 0 && options.some((o) => o.id === 'hub_close_icon')) {
    stage.addEventListener('click', () => {
      playUiSe('cancel');
      chooseInteraction(menu, 'hub_close_icon');
    });
  }

  const toolbar = document.createElement('div');
  toolbar.className = 'room-top-toolbar';
  const row = document.createElement('div');
  row.className = 'room-toolbar-row';

  const dock = document.createElement('div');
  dock.className = 'room-toolbar-dock';
  const helpPill = document.createElement('div');
  helpPill.className = 'room-toolbar-help';
  helpPill.textContent = panMeta.title;

  for (const icon of PS2_ICONS) {
    const optId = `hub_icon${icon.id}`;
    if (!options.some((o) => o.id === optId)) continue;
    const isActive = openIcon === icon.id || (openIcon === 0 && Number(vars.lastIcon) === icon.id);
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `room-icon-btn${isActive ? ' is-active' : ''}`;
    btn.dataset.icon = String(icon.id);
    btn.setAttribute('aria-label', icon.label);
    const img = document.createElement('img');
    img.className = 'room-icon-btn__sprite';
    img.src = `./game/ui/${icon.sprite}`;
    img.alt = icon.label;
    btn.append(img);
    btn.addEventListener('pointerenter', () => {
      helpPill.textContent = icon.label;
    });
    btn.addEventListener('pointerleave', () => {
      helpPill.textContent = panMeta.title;
    });
    btn.addEventListener('click', (event) => {
      event.stopPropagation();
      if (openIcon === icon.id && options.some((o) => o.id === 'hub_close_icon')) {
        playUiSe('cancel');
        chooseInteraction(menu, 'hub_close_icon');
      } else {
        playUiSe('chime');
        chooseInteraction(menu, optId);
      }
    });
    dock.append(btn);
  }
  row.append(dock);
  toolbar.append(row, helpPill);
  if (openIcon > 0) {
    const panel = buildPullDownPanel(menu, options, vars, openIcon);
    if (panel) toolbar.append(panel);
  }
  frag.append(toolbar);

  // 4. Top-right PS2 Date & Weather ribbon (lavender/sky capsule + overlapping weather orb)
  const dateBox = document.createElement('div');
  dateBox.className = `room-date-capsule tc-${tc}`;
  const dateText = document.createElement('span');
  dateText.className = 'room-date-capsule__text';
  dateText.textContent = `${vars.pmo ?? 4}月${vars.dy ?? 1}日 · 周${wdnLabel(vars)}`;
  const weatherImg = document.createElement('img');
  weatherImg.className = 'room-date-capsule__weather';
  weatherImg.src = `./game/ui/weather_${tc}.png`;
  weatherImg.alt = '';
  dateBox.append(dateText, weatherImg);
  frag.append(dateBox);

  // 5. Bottom-right Pink Piggy Bank ribbon & slim End Day / Param pills
  const bottomRight = document.createElement('div');
  bottomRight.className = 'room-bottom-right';
  const piggy = document.createElement('div');
  piggy.className = 'room-piggy-pill';
  const piggyImg = document.createElement('img');
  piggyImg.className = 'room-piggy-pill__icon';
  piggyImg.src = './game/ui/piggy.png';
  piggyImg.alt = '钱包';
  const piggyAmt = document.createElement('span');
  piggyAmt.textContent = `¥ ${Number(vars.m0 ?? 0)}`;
  piggy.append(piggyImg, piggyAmt);

  const actions = document.createElement('div');
  actions.className = 'room-end-actions';
  if (options.some((o) => o.id === 'stat')) {
    const statBtn = document.createElement('button');
    statBtn.type = 'button';
    statBtn.className = 'room-action-pill';
    statBtn.textContent = '参数';
    statBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      if (typeof window.openChobitsStatus === 'function') {
        window.openChobitsStatus();
      } else {
        chooseInteraction(menu, 'stat');
      }
    });
    actions.append(statBtn);
  }
  if (options.some((o) => o.id === 'end')) {
    const endBtn = document.createElement('button');
    endBtn.type = 'button';
    endBtn.className = 'room-action-pill room-action-pill--end';
    endBtn.textContent = '结束今天';
    endBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      chooseInteraction(menu, 'end');
    });
    actions.append(endBtn);
  }
  bottomRight.append(piggy, actions);
  frag.append(bottomRight);

  host.replaceChildren(frag);
}

function wdnLabel(vars) {
  return vars.wdn ?? '一';
}

function renderLegacyTouch(host, menu, options) {
  hideWakeOrb();
  host.className = 'room';
  setBodyFlags({ 'touch-sub-active': true });
  const stage = document.createElement('div');
  stage.className = 'room-stage';
  const chiCfg = chiLayoutForArea(2, 0);
  const chiWrap = document.createElement('div');
  chiWrap.className = 'room-chi-wrap';
  chiWrap.style.left = `${chiCfg.left - STAGE_X}px`;
  chiWrap.style.top = `${chiCfg.top}px`;
  chiWrap.style.width = `${chiCfg.width}px`;
  chiWrap.style.height = `${chiCfg.height}px`;
  const chiImg = document.createElement('img');
  chiImg.className = 'room-chi-sprite';
  chiImg.src = './game/ui/chi/chi_stand.png';
  chiImg.alt = '小唧';
  chiWrap.append(chiImg);
  for (const [key, label, hubId, cx, cy, w, h] of CHI_TOUCH_PARTS) {
    const optId = hubId.replace('hub_', '');
    if (!options.some((o) => o.id === optId)) continue;
    const partBtn = document.createElement('button');
    partBtn.type = 'button';
    partBtn.className = 'room-part touch-hotspot';
    partBtn.dataset.part = key;
    partBtn.dataset.partId = key;
    partBtn.setAttribute('aria-label', `触摸${label}`);
    partBtn.style.left = `${(cx - w / 2) * 100}%`;
    partBtn.style.top = `${(cy - h / 2) * 100}%`;
    partBtn.style.width = `${w * 100}%`;
    partBtn.style.height = `${h * 100}%`;
    partBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      chooseInteraction(menu, optId);
    });
    chiWrap.append(partBtn);
  }
  stage.append(chiWrap);

  const wrap = document.createElement('div');
  wrap.className = 'room-legacy-sub';
  if (options.some((o) => o.id === 'menu')) {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'room-action-pill';
    b.textContent = '返回房间';
    b.addEventListener('click', (event) => {
      event.stopPropagation();
      chooseInteraction(menu, 'menu');
    });
    wrap.append(b);
  }
  host.replaceChildren(stage, wrap);
}

function render({ scene, menu, options, vars }) {
  const host = ensureLayer();
  if (!host) return;
  const wakeMode = scene === 'L_S_01_0401_00.txt' && options.some((o) => o.id === 'click_other');
  const hubMode = scene === 'D_room.txt'
    && options.some((o) => o.id === 'go_area1')
    && options.some((o) => o.id.startsWith('hub_touch'));
  const legacyTouch = scene === 'D_room.txt' && !hubMode && options.some((o) => /^touch\d+$/.test(o.id));

  if (!wakeMode && !hubMode && !legacyTouch) {
    hideWakeOrb();
    host.className = '';
    host.onpointermove = null;
    host.onpointerleave = null;
    host.onclick = null;
    host.replaceChildren();
    setBodyFlags({});
    return;
  }
  if (wakeMode) {
    renderWake(host, menu);
    return;
  }
  if (hubMode) {
    renderUnifiedRoom(host, menu, options, vars);
    return;
  }
  renderLegacyTouch(host, menu, options);
}

async function init() {
  try {
    const [hitResp, menuResp] = await Promise.all([
      fetch('./game/room-hit.json'),
      fetch('./game/icon-menu.json'),
    ]);
    if (hitResp.ok) roomHitData = await hitResp.json();
    if (menuResp.ok) iconMenuData = await menuResp.json();
  } catch (error) {
    console.warn('room ui json load failed', error);
  }

  observeInteraction(render);

  // Keyboard arrow / A-D room panning
  window.addEventListener('keydown', (event) => {
    const state = readInteraction();
    if (state.scene !== 'D_room.txt' || !state.options.some((o) => o.id.startsWith('hub_touch'))) {
      return;
    }
    const area = Math.max(1, Math.min(3, Number(state.vars.roomHotspotArea ?? 2) || 2));
    if (event.key === 'Escape' && Number(state.vars.openIcon ?? 0) > 0 && state.options.some((o) => o.id === 'hub_close_icon')) {
      playUiSe('cancel');
      chooseInteraction(state.menu, 'hub_close_icon');
      return;
    }
    if (event.key === 'ArrowLeft' || event.key === 'a' || event.key === 'A') {
      if (area > 1) {
        playUiSe('switch');
        chooseInteraction(state.menu, `go_area${area - 1}`);
      }
    } else if (event.key === 'ArrowRight' || event.key === 'd' || event.key === 'D') {
      if (area < 3) {
        playUiSe('switch');
        chooseInteraction(state.menu, `go_area${area + 1}`);
      }
    }
  });

  window.inspectTouchScreen = () => {
    const state = readInteraction();
    return {
      scene: state.scene,
      layerClass: layer?.className || '',
      wakeMaskReady: Boolean(wakeMask),
      area: Number(state.vars.roomHotspotArea ?? -1),
      openIcon: Number(state.vars.openIcon ?? 0),
      partBoxes: [...document.querySelectorAll('.room-part, .touch-wake-zone')].map((element) => ({
        part: element.dataset.part,
        label: element.getAttribute('aria-label'),
        left: parseFloat(element.style.left),
        top: parseFloat(element.style.top),
        width: parseFloat(element.style.width),
        height: parseFloat(element.style.height),
      })),
    };
  };

  window.inspectRoomHotspots = () => {
    const state = readInteraction();
    return {
      area: Number(state.vars.roomHotspotArea ?? -1),
      lastClick: lastClickMeta,
      labels: [...document.querySelectorAll('.room-hotspot')].map((button) => button.getAttribute('aria-label')),
      boxes: [...document.querySelectorAll('.room-hotspot')].map((button) => ({
        slot: Number(button.dataset.slot),
        left: parseFloat(button.style.left),
        top: parseFloat(button.style.top),
        width: parseFloat(button.style.width),
        height: parseFloat(button.style.height),
      })),
    };
  };
}

init();
