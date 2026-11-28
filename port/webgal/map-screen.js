// PS2 (SLPM-65255) Outing Map & Shop screen driven directly from A000/A00F & map.json / shop.json
import { chooseInteraction, observeInteraction } from './interaction-runtime.js';
import { playUiSe } from './chobits-sfx.js';

const STAGE_SCALE = 3; // 640x480 PS2 stage centered at left=320 inside #root 2560x1440

// Disjoint core hitboxes inside the 640x480 stage so neighboring islands never intercept clicks
const ISLAND_CORE_HITBOX = {
  0: { x: 32, y: 32, w: 102, h: 220 },
  1: { x: 32, y: 312, w: 258, h: 136 },
  2: { x: 155, y: 32, w: 235, h: 168 },
  3: { x: 320, y: 315, w: 288, h: 135 },
  4: { x: 405, y: 32, w: 203, h: 218 },
  5: { x: 160, y: 210, w: 210, h: 98 },
};

const DISTRICT_NAMES = [
  '商业街西',
  '站前大街',
  '本须和住宅区',
  '高架桥·公园',
  '繁华购物区',
  '海滨栈道',
];

const MAP_EBG_URL = 'url("./game/ui/map_sky.png")';

let data = null;
let shopData = null;
let layer = null;
let shopLayer = null;
let activePage = -1;
let peopleKey = '';
let activeShop = -1;
let shopKey = '';
let activeMenu;
let rendered = false;
let lastVars = {};
let savedEbgImage = null;

function syncMapEbg(active) {
  const ebg = document.getElementById('ebg');
  const overlay = document.getElementById('ebgOverlay');
  if (active) {
    if (ebg) {
      if (savedEbgImage === null) savedEbgImage = ebg.style.backgroundImage || '';
      ebg.style.backgroundImage = MAP_EBG_URL;
    }
    if (overlay) {
      for (const anim of overlay.getAnimations?.() ?? []) anim.cancel();
      overlay.style.opacity = '0';
    }
    return;
  }
  if (savedEbgImage !== null) {
    if (ebg && ebg.style.backgroundImage.includes('map_sky.png')) {
      ebg.style.backgroundImage = savedEbgImage;
    }
    savedEbgImage = null;
  }
}

function ensureLayer() {
  const root = document.querySelector('#root');
  if (!root) return null;
  if (!layer || !layer.isConnected) {
    layer = document.createElement('div');
    layer.id = 'map-screen-layer';
    layer.setAttribute('aria-label', '外出地图');
    root.append(layer);
  }
  return layer;
}

function syncHideChrome() {
  const active =
    document.documentElement.classList.contains('map-screen-active') ||
    document.documentElement.classList.contains('shop-screen-active') ||
    document.documentElement.classList.contains('wake-active') ||
    document.documentElement.classList.contains('room-hub-active') ||
    document.documentElement.classList.contains('slot-machine-active');
  document.documentElement.classList.toggle('chobits-hide-textbox', active);
  document.body?.classList.toggle('chobits-hide-textbox', active);
}

function hide() {
  if (layer) layer.replaceChildren();
  activePage = -1;
  peopleKey = '';
  rendered = false;
  syncMapEbg(false);
  document.documentElement.classList.remove('map-screen-active');
  document.body?.classList.remove('map-screen-active');
  syncHideChrome();
}

function ensureShopLayer() {
  const root = document.querySelector('#root');
  if (!root) return null;
  if (!shopLayer || !shopLayer.isConnected) {
    shopLayer = document.createElement('div');
    shopLayer.id = 'shop-screen-layer';
    shopLayer.setAttribute('aria-label', '商店');
    root.append(shopLayer);
  }
  return shopLayer;
}

function hideShop() {
  if (shopLayer) shopLayer.replaceChildren();
  activeShop = -1;
  shopKey = '';
  document.documentElement.classList.remove('shop-screen-active');
  document.body?.classList.remove('shop-screen-active');
  syncHideChrome();
}

function shopById(id) {
  return (shopData?.shops ?? []).find((shop) => Number(shop.id) === Number(id)) ?? null;
}

function controlButton(text, className, onClick) {
  const button = document.createElement('button');
  button.type = 'button';
  button.className = `map-screen__control ${className ?? ''}`.trim();
  button.textContent = text;
  button.addEventListener('click', (event) => {
    event.stopPropagation();
    onClick();
  });
  return button;
}

function renderShop(shop, vars, menu) {
  const host = ensureShopLayer();
  if (!host) return;
  const money = Number(vars.m0 ?? 0) + Number(vars.m1 ?? 0);
  const point = Number(vars.shopPoint ?? 0);
  const pointName = (data?.pages ?? [])
    .flatMap((page) => page.points)
    .find((item) => Number(item.id) === point)?.name ?? '商店';

  const panel = document.createElement('div');
  panel.className = 'shop-screen';
  panel.dataset.shop = String(shop.id);

  const head = document.createElement('div');
  head.className = 'shop-screen__head';
  const title = document.createElement('span');
  title.className = 'shop-screen__title';
  title.textContent = pointName;
  const purse = document.createElement('span');
  purse.className = 'shop-screen__money';
  const pImg = document.createElement('img');
  pImg.src = './game/ui/piggy.png';
  pImg.alt = '';
  const pAmt = document.createElement('span');
  pAmt.textContent = `¥ ${money}`;
  purse.append(pImg, pAmt);
  head.append(title, purse);

  const list = document.createElement('ul');
  list.className = 'shop-screen__items';
  shop.items.forEach((item, index) => {
    const row = document.createElement('li');
    row.className = 'shop-screen__row';
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'shop-screen__item';
    button.dataset.index = String(index);
    button.textContent = item.label;
    button.addEventListener('click', (event) => {
      event.stopPropagation();
      playUiSe('confirm');
      chooseInteraction(menu, `shop${shop.id}_${index}`);
    });
    const price = document.createElement('span');
    price.className = 'shop-screen__price';
    price.textContent = item.price > 0 ? `${item.price} 日元` : '';
    row.append(button, price);
    list.append(row);
  });

  const foot = document.createElement('div');
  foot.className = 'shop-screen__foot';
  foot.append(controlButton('离开商店', 'shop-screen__exit', () => {
    playUiSe('cancel');
    chooseInteraction(menu, `shop${shop.id}_exit`);
  }));

  panel.append(head, list, foot);
  host.replaceChildren(panel);
  activeShop = Number(shop.id);
  document.documentElement.classList.add('shop-screen-active');
  document.body?.classList.add('shop-screen-active');
  syncHideChrome();
}

function readPeopleMap(vars) {
  const slots = data?.personSlots ?? [];
  const byPoint = new Map();
  for (let slot = 0; slot < slots.length; slot++) {
    const record = Number(vars[`pr${slot}`] ?? -1);
    if (record < 0) continue;
    const id = Number(slots[slot]?.[record] ?? 0);
    if (id > 0) {
      if (!byPoint.has(id)) byPoint.set(id, []);
      byPoint.get(id).push(slot);
    }
  }
  return byPoint;
}

function isPointUnlocked(pointId, vars) {
  const flag = data?.pointFlags?.[String(pointId)];
  if (flag === undefined || flag === null || Number(flag) < 0) return true;
  return Number(vars?.[`f${flag}`] ?? 0) === 1;
}

function render(page, peopleMap) {
  const host = ensureLayer();
  if (!host) return;
  const pageData = data.pages.find((item) => item.page === page);
  if (!pageData) { hide(); return; }

  const stage = document.createElement('div');
  stage.className = 'map-stage';

  const banner = document.createElement('div');
  banner.className = 'map-banner';
  banner.setAttribute('aria-label', '外出地图');
  banner.innerHTML = `<svg class="map-banner__foot" viewBox="0 0 64 72" aria-hidden="true"><path d="M23 24c11-2 20 8 18 22-1 11-5 20-13 21-9 1-14-8-14-20 0-12 2-21 9-23z" fill="#c94b98"/><circle cx="11" cy="18" r="4.5" fill="#d957a6"/><circle cx="21" cy="12" r="5" fill="#d957a6"/><circle cx="32" cy="11" r="4.8" fill="#d957a6"/><circle cx="42" cy="14" r="4.2" fill="#d957a6"/><circle cx="51" cy="19" r="3.6" fill="#d957a6"/></svg><span class="map-banner__title">外出地图</span>`;
  stage.append(banner);

  // Render all 6 painted PS2 town islands (full visuals + disjoint hitboxes)
  const islands = data.islands ?? [];
  for (const isl of islands) {
    const isAct = isl.page === page;
    const vis = document.createElement('div');
    vis.className = `map-island-vis${isAct ? ' is-active' : ''}`;
    vis.style.left = `${isl.x * STAGE_SCALE}px`;
    vis.style.top = `${isl.y * STAGE_SCALE}px`;
    vis.style.width = `${isl.w * STAGE_SCALE}px`;
    vis.style.height = `${isl.h * STAGE_SCALE}px`;

    const img = document.createElement('img');
    img.className = 'map-island__img';
    img.src = `./game/ui/map_island_${isl.page}.png`;
    img.alt = '';
    vis.append(img);
    stage.append(vis);

    const hit = ISLAND_CORE_HITBOX[isl.page] || isl;
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.className = `map-island${isAct ? ' is-active' : ''}`;
    btn.dataset.page = String(isl.page);
    btn.setAttribute('aria-label', DISTRICT_NAMES[isl.page] || `区域 ${isl.page + 1}`);
    btn.style.left = `${hit.x * STAGE_SCALE}px`;
    btn.style.top = `${hit.y * STAGE_SCALE}px`;
    btn.style.width = `${hit.w * STAGE_SCALE}px`;
    btn.style.height = `${hit.h * STAGE_SCALE}px`;

    btn.addEventListener('pointerenter', () => vis.classList.add('is-hover'));
    btn.addEventListener('pointerleave', () => vis.classList.remove('is-hover'));
    btn.addEventListener('click', (event) => {
      event.stopPropagation();
      if (!isAct) {
        playUiSe('jump');
        chooseInteraction(activeMenu, `map_p${isl.page}`);
      }
    });
    stage.append(btn);
  }

  // Destination pins & PS2 character chibi badges on active district
  const visiblePoints = pageData.points.filter((point) => isPointUnlocked(point.id, lastVars));
  for (const point of visiblePoints) {
    const box = document.createElement('div');
    box.className = 'map-screen__point';
    box.dataset.point = String(point.id);
    box.style.left = `${(point.x - point.icon / 2) * STAGE_SCALE}px`;
    box.style.top = `${(point.y - point.icon / 2) * STAGE_SCALE}px`;
    box.style.width = `${point.icon * STAGE_SCALE}px`;
    box.style.height = `${point.icon * STAGE_SCALE}px`;

    const pin = document.createElement('button');
    pin.type = 'button';
    pin.className = 'map-screen__pin';
    pin.dataset.point = String(point.id);
    pin.setAttribute('aria-label', point.name);
    pin.addEventListener('click', (event) => {
      event.stopPropagation();
      playUiSe('confirm');
      chooseInteraction(activeMenu, `mp${point.id - 1}`);
    });

    const crowdedBelow = visiblePoints.some((other) => (
      other.id !== point.id
      && Math.abs(other.x - point.x) * STAGE_SCALE < 150
      && other.y > point.y
      && (other.y - point.y) * STAGE_SCALE < 96
    ));
    const name = document.createElement('span');
    name.className = crowdedBelow
      ? 'map-screen__name map-screen__name--above'
      : 'map-screen__name';
    name.textContent = point.name;

    box.append(pin, name);
    const charSlots = peopleMap.get(point.id);
    if (charSlots && charSlots.length > 0) {
      box.classList.add('map-screen__point--person');
      const wrap = document.createElement('span');
      wrap.className = 'map-screen__persons';
      for (const slot of charSlots) {
        const badge = document.createElement('img');
        badge.className = 'map-screen__person';
        badge.dataset.slot = String(slot);
        badge.src = `./game/ui/map_char_${slot}.png`;
        badge.alt = '登场人物';
        wrap.append(badge);
      }
      box.append(wrap);
    }
    stage.append(box);
  }

  // Top-right HUD: Date/Weather capsule + clean location list for current district
  const tc = Math.max(0, Math.min(2, Number(lastVars.tc ?? 0)));
  const hudRight = document.createElement('div');
  hudRight.className = 'map-hud-right';
  const datePill = document.createElement('div');
  datePill.className = `map-date-pill tc-${tc}`;
  const dateText = document.createElement('span');
  dateText.className = 'map-date-pill__text';
  dateText.textContent = `${lastVars.pmo ?? 4}月${lastVars.dy ?? 1}日 · 周${lastVars.wdn ?? '一'}`;
  datePill.append(dateText);
  hudRight.append(datePill);

  const listCard = document.createElement('div');
  listCard.className = 'map-list-card';
  const pageIndex = data.pages.findIndex((item) => item.page === page);
  const pageCount = data.pages.length;
  const cardTitle = document.createElement('div');
  cardTitle.className = 'map-list-card__title';
  cardTitle.textContent = `${DISTRICT_NAMES[page] || `区域 ${pageIndex + 1}`} · 可选地点`;
  const itemsWrap = document.createElement('div');
  itemsWrap.className = 'map-list-card__items';
  for (const point of visiblePoints) {
    const itemBtn = document.createElement('button');
    itemBtn.type = 'button';
    itemBtn.className = 'map-list-btn';
    const lbl = document.createElement('span');
    lbl.textContent = point.name;
    itemBtn.append(lbl);
    const charSlots = peopleMap.get(point.id);
    if (charSlots && charSlots.length > 0) {
      const chibi = document.createElement('img');
      chibi.className = 'map-list-btn__chibi';
      chibi.src = `./game/ui/map_char_${charSlots[0]}.png`;
      chibi.alt = '有人';
      itemBtn.append(chibi);
    }
    itemBtn.addEventListener('click', (event) => {
      event.stopPropagation();
      playUiSe('confirm');
      chooseInteraction(activeMenu, `mp${point.id - 1}`);
    });
    itemsWrap.append(itemBtn);
  }
  listCard.append(cardTitle, itemsWrap);
  hudRight.append(listCard);

  // Bottom bar: District switcher, Go Home, Pink Piggy Bank
  const bar = document.createElement('div');
  bar.className = 'map-screen__bar';
  const goToPage = (index) => {
    playUiSe('switch');
    chooseInteraction(activeMenu, `map_p${data.pages[index].page}`);
  };

  const barLeft = document.createElement('div');
  barLeft.className = 'map-screen__bar-left';
  const label = document.createElement('span');
  label.className = 'map-screen__page';
  label.textContent = `${DISTRICT_NAMES[page] || '地图'} (${pageIndex + 1}/${pageCount})`;
  barLeft.append(
    label,
    controlButton('上一区', 'map-screen__prev', () => goToPage((pageIndex - 1 + pageCount) % pageCount)),
    controlButton('下一区', 'map-screen__next', () => goToPage((pageIndex + 1) % pageCount)),
    controlButton('回家', 'map-screen__home', () => {
      playUiSe('cancel');
      chooseInteraction(activeMenu, 'home');
    }),
  );

  const piggy = document.createElement('div');
  piggy.className = 'map-piggy-pill';
  const pImg = document.createElement('img');
  pImg.src = './game/ui/piggy.png';
  pImg.alt = '钱包';
  const pAmt = document.createElement('span');
  pAmt.textContent = `¥ ${Number(lastVars.m0 ?? 0) + Number(lastVars.m1 ?? 0)}`;
  piggy.append(pImg, pAmt);

  bar.append(barLeft, piggy);
  stage.append(bar);

  host.replaceChildren(stage, hudRight);
  activePage = page;
  rendered = true;
  syncMapEbg(true);
  document.documentElement.classList.add('map-screen-active');
  document.body?.classList.add('map-screen-active');
  syncHideChrome();
}

function update({ scene, menu, options, vars, blocked }) {
  lastVars = vars || {};
  const page = Number(vars.mapPage ?? -1);
  const peopleMap = readPeopleMap(vars);
  const unlockKey = Object.values(data?.pointFlags ?? {}).map((f) => Number(vars[`f${f}`] ?? 0)).join('');
  const key = [...peopleMap.entries()].map(([id, sl]) => `${id}:${sl.join('.')}`).sort().join(',') + '|' + unlockKey;
  const inOuting = scene === 'D_out.txt' && !blocked;
  const ready = options.some((option) => option.id === 'home');

  const shopOpen = Number(vars.shopOpen ?? 0);
  const shop = shopData ? shopById(vars.shopId ?? -1) : null;
  const listUp = shop && options.some((option) => option.id === `shop${shop.id}_exit`);
  const shopDialogue = shop && options.some((option) => option.id === `shop${shop.id}_pay`);

  if (!inOuting || page < 0 || !(ready || listUp || shopDialogue)) {
    activeMenu = undefined;
    if (rendered || activePage !== -1) hide();
    hideShop();
    document.documentElement.classList.remove('shop-dialog-active');
    return;
  }
  const menuChanged = activeMenu !== menu;
  activeMenu = menu;
  if (page !== activePage || key !== peopleKey || menuChanged) {
    peopleKey = key;
    render(page, peopleMap);
  }

  if (shopOpen > 0 && listUp) {
    const next = `${shop.id}:${vars.m0}:${vars.m1}:${vars.shopPoint}`;
    if (next !== shopKey || menuChanged) {
      shopKey = next;
      renderShop(shop, vars, menu);
    }
  } else if (activeShop !== -1) {
    hideShop();
  }
  document.documentElement.classList.toggle('shop-dialog-active', Boolean(shopDialogue));
}

async function load() {
  try {
    const response = await fetch('./game/map.json');
    if (!response.ok) return;
    data = await response.json();
    const shops = await fetch('./game/shop.json');
    if (shops.ok) shopData = await shops.json();
  } catch (error) {
    console.warn('outing map unavailable', error);
    return;
  }
  observeInteraction(update);

  window.inspectShopScreen = () => ({
    shop: activeShop,
    labels: [...document.querySelectorAll('.shop-screen__item')].map((button) => button.textContent),
    prices: [...document.querySelectorAll('.shop-screen__row')].map((row) => {
      const price = row.querySelector('.shop-screen__price')?.textContent ?? '';
      return Number(price.replace(/\D/g, '')) || 0;
    }),
    title: document.querySelector('.shop-screen__title')?.textContent ?? '',
    money: (() => {
      const text = document.querySelector('.shop-screen__money')?.textContent ?? '';
      return Number(text.replace(/\D/g, '')) || 0;
    })(),
    controls: [...document.querySelectorAll('.shop-screen__foot button')].map((button) => button.textContent),
  });

  window.inspectMapScreen = () => ({
    page: activePage,
    labels: [...document.querySelectorAll('.map-screen__point')]
      .map((box) => box.querySelector('.map-screen__name')?.textContent ?? box.textContent),
    people: [...document.querySelectorAll('.map-screen__point--person')]
      .map((box) => Number(box.dataset.point)),
    boxes: [...document.querySelectorAll('.map-screen__point')].map((box) => ({
      id: Number(box.dataset.point),
      left: parseFloat(box.style.left),
      top: parseFloat(box.style.top),
      width: parseFloat(box.style.width),
      height: parseFloat(box.style.height),
      pin: (() => {
        const pin = box.querySelector('.map-screen__pin');
        if (!pin) return null;
        return { width: parseFloat(getComputedStyle(pin).width), height: parseFloat(getComputedStyle(pin).height) };
      })(),
    })),
    controls: [...document.querySelectorAll('.map-screen__control')].map((button) => button.textContent),
  });
}

load();
