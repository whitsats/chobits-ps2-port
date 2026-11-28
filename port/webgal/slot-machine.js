// PS2 (SLPM-65255) Weekly Schedule & 7-Reel Slot Machine UI over sunset room
import { chooseInteraction, observeInteraction, readInteraction } from './interaction-runtime.js';
import { computeSlotBonusVoiceClips, playUiSe, playUiVoiceQueue } from './chobits-sfx.js';

const MONTHS = {
  4: 30, 5: 31, 6: 30, 7: 31, 8: 31, 9: 30,
  10: 31, 11: 30, 12: 31, 13: 31, 14: 28, 15: 31,
};

const ACTIVITIES = {
  1: { name: '打工', card: 'wcard_1.png' },
  2: { name: '补习班', card: 'wcard_2.png' },
  3: { name: '工＋补', card: 'wcard_1.png' },
  4: { name: '外出', card: 'wcard_4.png' },
  5: { name: '和小唧外出', card: 'wcard_5.png' },
  6: { name: '休息', card: 'wcard_6.png' },
  7: { name: '考试', card: 'wcard_7.png' },
};

const SPIN_POOL = ['wcard_1.png', 'wcard_2.png', 'wcard_4.png', 'wcard_6.png'];

let layer = null;
let stageEl = null;
let colEls = [];
let reelTimer = null;
let spinTick = 0;
let resultVoiceKey = '';

function ensureLayer() {
  const root = document.querySelector('#root');
  if (!root) return null;
  if (!layer || !layer.isConnected) {
    layer = document.createElement('div');
    layer.id = 'slot-machine-layer';
    layer.setAttribute('aria-label', '周日程排期');
    root.append(layer);
    stageEl = null;
    colEls = [];
  }
  return layer;
}

function setActiveFlag(active) {
  document.documentElement.classList.toggle('slot-machine-active', active);
  document.body?.classList.toggle('slot-machine-active', active);
  const hide = active ||
    document.documentElement.classList.contains('wake-active') ||
    document.documentElement.classList.contains('room-hub-active') ||
    document.documentElement.classList.contains('map-screen-active') ||
    document.documentElement.classList.contains('shop-screen-active');
  document.documentElement.classList.toggle('chobits-hide-textbox', hide);
  document.body?.classList.toggle('chobits-hide-textbox', hide);
}

function stopReelAnim() {
  if (reelTimer !== null) {
    clearInterval(reelTimer);
    reelTimer = null;
  }
}

function weekDates(vars) {
  let mo = Number(vars.mo ?? 4);
  let dy = Number(vars.dy ?? 1);
  const out = [];
  for (let i = 0; i < 7; i++) {
    dy += 1;
    if (dy > (MONTHS[mo] || 30)) {
      dy = 1;
      mo += 1;
    }
    const pmo = mo > 12 ? mo - 12 : mo;
    out.push({ mo: pmo, dy });
  }
  return out;
}

function detectMode(scene, options) {
  if (scene !== 'W_plan.txt') return null;
  if (options.some((o) => o.id === 'slot_stop')) return 'spin';
  if (options.some((o) => o.id === 'slot_commit')) return 'result';
  if (options.some((o) => o.id === 'slot') && options.some((o) => o.id === 'manual')) return 'select';
  if (options.some((o) => o.id === 'commit_week')) return 'review';
  if (options.some((o) => /^m\d+_\d+$/.test(o.id))) return 'manual';
  return null;
}

function activeManualDay(options) {
  const hit = options.find((o) => /^m(\d+)_\d+$/.test(o.id));
  return hit ? Number(hit.id.match(/^m(\d+)_/)[1]) : 0;
}

function computeBreakdown(vars) {
  const best = Number(vars.slotBest ?? 0);
  const chis = Number(vars.slotChis ?? 0);
  const matchBonus = best >= 7 ? 3000 : best >= 6 ? 1000 : best >= 5 ? 500 : best >= 4 ? 100 : 0;
  const chiBonus = { 3: 100, 4: 300, 5: 500, 6: 1000, 7: 2000 }[chis] || 0;
  return { matchBonus, chiBonus, total: Number(vars.slotBonus ?? matchBonus + chiBonus) };
}

function computeMatchIndices(vars, settledCount) {
  const matchCols = new Set();
  const counts = new Map();
  const acts = Array.from({ length: settledCount }, (_, i) => Number(vars[`a${i}`] ?? 0));
  for (const act of acts) {
    if (act > 0) counts.set(act, (counts.get(act) || 0) + 1);
  }
  acts.forEach((act, i) => {
    if ((counts.get(act) || 0) >= 4) matchCols.add(i);
  });
  return matchCols;
}

function ensureStageShell(host) {
  if (stageEl && stageEl.isConnected && colEls.length === 7) return stageEl;
  stageEl = document.createElement('div');
  stageEl.className = 'slot-stage';

  const chi = document.createElement('img');
  chi.className = 'slot-chi-bg';
  chi.src = './game/ui/chi/chi_stand.png';
  chi.alt = '';

  const dateCap = document.createElement('div');
  dateCap.className = 'slot-date-capsule';
  const dateTxt = document.createElement('span');
  dateTxt.className = 'slot-date-capsule__text';
  dateCap.append(dateTxt);

  const panel = document.createElement('div');
  panel.className = 'slot-panel';

  const head = document.createElement('div');
  head.className = 'slot-head';
  const headL = document.createElement('div');
  headL.className = 'slot-head__left';
  const hdrImg = document.createElement('img');
  hdrImg.className = 'slot-title-sprite';
  hdrImg.src = './game/ui/weekly_header.png';
  hdrImg.alt = 'Weekly Schedule';
  const rangeBadge = document.createElement('span');
  rangeBadge.className = 'slot-range-badge';
  headL.append(hdrImg, rangeBadge);
  const headR = document.createElement('div');
  headR.className = 'slot-head__badges';
  head.append(headL, headR);

  const grid = document.createElement('div');
  grid.className = 'slot-grid';
  colEls = [];
  for (let i = 0; i < 7; i++) {
    const col = document.createElement('div');
    col.className = `slot-col${i === 6 ? ' is-sun' : ''}`;
    const heartBtn = document.createElement('button');
    heartBtn.type = 'button';
    heartBtn.className = 'slot-col__heart-btn';
    heartBtn.setAttribute('aria-label', '当前日');
    heartBtn.hidden = true;
    const heart = document.createElement('img');
    heart.className = 'slot-col__heart';
    heart.src = './game/ui/cursor_heart.png';
    heart.alt = '';
    heartBtn.append(heart);
    const wday = document.createElement('img');
    wday.className = 'slot-col__wday';
    wday.src = `./game/ui/wday_${i}.png`;
    wday.alt = `周${'一二三四五六日'[i]}`;
    const dText = document.createElement('div');
    dText.className = 'slot-col__date';
    const cardBox = document.createElement('div');
    cardBox.className = 'slot-col__card';
    const cardImg = document.createElement('img');
    cardImg.className = 'slot-col__card-img';
    cardImg.src = './game/ui/wcard_blank.png';
    cardBox.append(cardImg);
    const actLbl = document.createElement('div');
    actLbl.className = 'slot-col__act';
    const chiTile = document.createElement('img');
    chiTile.className = 'slot-col__chi';
    chiTile.src = './game/ui/weekly_chi_badge.png';
    chiTile.alt = '';
    col.append(heartBtn, wday, dText, cardBox, actLbl, chiTile);
    grid.append(col);
    colEls.push({ col, heart: heartBtn, dText, cardBox, cardImg, actLbl, chiTile });
  }
  panel.append(head, grid);

  const footer = document.createElement('div');
  footer.className = 'slot-footer-bar';
  const sumomoWrap = document.createElement('div');
  sumomoWrap.className = 'slot-sumomo-wrap';
  const sumomo = document.createElement('img');
  sumomo.className = 'slot-sumomo-img';
  sumomo.src = './game/ui/sumomo_normal.png';
  sumomo.alt = '丝茉茉';
  sumomoWrap.append(sumomo);

  const wingBox = document.createElement('div');
  wingBox.className = 'slot-wing-box';
  const promptEl = document.createElement('div');
  promptEl.className = 'slot-wing-box__prompt';
  const ctrlRow = document.createElement('div');
  ctrlRow.className = 'slot-controls-row';
  const actions = document.createElement('div');
  actions.className = 'slot-actions';
  const piggy = document.createElement('div');
  piggy.className = 'slot-piggy-pill';
  const pImg = document.createElement('img');
  pImg.src = './game/ui/piggy.png';
  pImg.alt = '金钱';
  const pAmt = document.createElement('span');
  piggy.append(pImg, pAmt);
  ctrlRow.append(actions, piggy);
  wingBox.append(promptEl, ctrlRow);
  footer.append(sumomoWrap, wingBox);

  stageEl.append(chi, dateCap, panel, footer);
  host.replaceChildren(stageEl);
  return stageEl;
}

function render(state) {
  const { scene, menu, options, vars } = state;
  const mode = detectMode(scene, options);
  if (!mode) {
    stopReelAnim();
    resultVoiceKey = '';
    if (layer) layer.replaceChildren();
    stageEl = null;
    colEls = [];
    setActiveFlag(false);
    return;
  }
  const host = ensureLayer();
  if (!host) return;
  setActiveFlag(true);
  const stage = ensureStageShell(host);

  const dates = weekDates(vars);
  const slotDay = Math.max(0, Math.min(7, Number(vars.slotDay ?? 0)));
  const sty = Number(vars.sty ?? 0);
  const manualDay = mode === 'manual' ? activeManualDay(options) : -1;
  const activeCol = mode === 'spin' ? slotDay : mode === 'manual' ? manualDay : -1;
  const settledCount = mode === 'result' || mode === 'review' ? 7 : mode === 'spin' ? slotDay : mode === 'manual' ? manualDay : 0;
  const streakCols = computeMatchIndices(vars, settledCount);

  const rawMo = Number(vars.mo ?? 4);
  const displayMo = rawMo > 12 ? rawMo - 12 : rawMo;
  stage.querySelector('.slot-date-capsule__text').textContent =
    `${displayMo}月${vars.dy ?? 1}日 · 周${vars.wdn ?? '日'}`;
  stage.querySelector('.slot-range-badge').textContent =
    `${dates[0].mo}/${dates[0].dy} - ${dates[6].mo}/${dates[6].dy}`;

  const headR = stage.querySelector('.slot-head__badges');
  const badges = [];
  const { matchBonus, chiBonus, total } = computeBreakdown(vars);
  if (mode === 'spin' || mode === 'result') {
    const c1 = document.createElement('span');
    c1.className = 'slot-stat-chip';
    c1.textContent = `同图最多 ${vars.slotBest ?? 0} 天`;
    const c2 = document.createElement('span');
    c2.className = 'slot-stat-chip';
    c2.textContent = `小唧打工 ${vars.slotChis ?? 0} 天`;
    badges.push(c1, c2);
    if (mode === 'result') {
      const c3 = document.createElement('span');
      c3.className = 'slot-stat-chip is-bonus';
      c3.textContent = `奖金 +¥${total}`;
      badges.push(c3);
    }
  } else if (Number(vars.f402 ?? 0) === 1) {
    const c1 = document.createElement('span');
    c1.className = 'slot-stat-chip is-bonus';
    c1.textContent = '小唧同行已解锁';
    badges.push(c1);
  }
  headR.replaceChildren(...badges);

  const spinningImgs = [];
  for (let i = 0; i < 7; i++) {
    const { col, heart, dText, cardBox, cardImg, actLbl, chiTile } = colEls[i];
    const isAct = i === activeCol;
    const settled = mode === 'result' || mode === 'review' || (mode === 'spin' && i < slotDay) || (mode === 'manual' && i < manualDay);
    const isStreak = streakCols.has(i);
    const hasChi = Number(vars[`cb${i}`] ?? 0) === 1 && (settled || mode === 'select');
    chiTile.classList.toggle('is-on', hasChi);
    col.className = `slot-col${i === 6 ? ' is-sun' : ''}${isAct ? ' is-active' : ''}${settled ? ' is-done stopped' : ''}${isStreak ? ' slot-reel--streak' : ''}`;
    heart.hidden = !isAct;
    heart.className = `slot-col__heart-btn${isAct && mode === 'spin' ? ' active-cursor' : ''}`;
    heart.onclick = (isAct && mode === 'spin')
      ? (e) => { e.stopPropagation(); chooseInteraction(menu, 'slot_stop'); }
      : null;

    dText.textContent = `${dates[i].mo}/${dates[i].dy}`;
    const actId = Number(vars[`a${i}`] ?? 0);
    const spinning = !settled && (mode === 'spin');
    cardBox.classList.toggle('is-spinning', spinning);
    cardImg.classList.toggle('slot-card-spinning', spinning);

    if (settled && ACTIVITIES[actId]) {
      cardImg.src = `./game/ui/${ACTIVITIES[actId].card}`;
      actLbl.textContent = ACTIVITIES[actId].name;
    } else if (isAct && mode === 'spin') {
      if (sty === 4) {
        cardImg.src = './game/ui/wcard_7.png';
        actLbl.textContent = '考试日 (固定)';
      } else {
        cardImg.src = `./game/ui/${SPIN_POOL[(spinTick + i) % SPIN_POOL.length]}`;
        actLbl.textContent = sty >= 2 ? '含考试锁定' : '转轮中…';
        spinningImgs.push(cardImg);
      }
    } else if (spinning) {
      if (!cardImg.dataset.spinBound) {
        cardImg.src = `./game/ui/${SPIN_POOL[(spinTick + i) % SPIN_POOL.length]}`;
        cardImg.dataset.spinBound = '1';
      }
      actLbl.textContent = '待停';
      spinningImgs.push(cardImg);
    } else if (isAct && mode === 'manual') {
      cardImg.src = './game/ui/wcard_blank.png';
      actLbl.textContent = '选择中…';
    } else if (mode === 'select' && ACTIVITIES[actId]) {
      cardImg.src = `./game/ui/${ACTIVITIES[actId].card}`;
      actLbl.textContent = ACTIVITIES[actId].name;
    } else {
      cardImg.src = './game/ui/wcard_blank.png';
      actLbl.textContent = '待定';
    }
  }

  stopReelAnim();
  if (spinningImgs.length > 0) {
    reelTimer = setInterval(() => {
      spinTick += 1;
      spinningImgs.forEach((im, idx) => {
        if (!im.isConnected) return stopReelAnim();
        im.src = `./game/ui/${SPIN_POOL[(spinTick + idx) % SPIN_POOL.length]}`;
      });
      if (!state.blocked) playUiSe('tick', 110);
    }, 95);
  }

  if (mode === 'result') {
    const rKey = `${vars.wk ?? 0}:${vars.slotBest ?? 0}:${vars.slotChis ?? 0}:${vars.slotBonus ?? 0}`;
    if (resultVoiceKey !== rKey && !state.blocked) {
      resultVoiceKey = rKey;
      playUiSe('chime');
      const clips = computeSlotBonusVoiceClips(vars);
      if (clips.length) playUiVoiceQueue(clips);
    }
  } else {
    resultVoiceKey = '';
  }

  stage.querySelector('.slot-sumomo-img').src =
    (mode === 'result' && total > 0) ? './game/ui/sumomo_happy.png' : './game/ui/sumomo_normal.png';

  const promptEl = stage.querySelector('.slot-wing-box__prompt');
  if (mode === 'select') {
    promptEl.textContent = '新的一周开始啦！要如何安排本周的日程呢？';
  } else if (mode === 'spin') {
    promptEl.textContent = sty === 4
      ? `周${'一二三四五六日'[slotDay]}（${dates[slotDay].mo}/${dates[slotDay].dy}）是考试日，请按下停止确认！`
      : `请按下“停下转轮”，决定周${'一二三四五六日'[slotDay]}（${dates[slotDay].mo}/${dates[slotDay].dy}）的安排！`;
  } else if (mode === 'result') {
    promptEl.textContent = total > 0
      ? `本周日程完成！同图奖励 ¥${matchBonus} + 小唧打工奖励 ¥${chiBonus}，共获 ¥${total}！`
      : '本周日程全部敲定啦！点击确认开始新的一周吧。';
  } else if (mode === 'review') {
    promptEl.textContent = '本周安排已列在上方日程表，确认后就出发吧！';
  } else {
    promptEl.textContent = `请选择周${'一二三四五六日'[manualDay]}（${dates[manualDay].mo}/${dates[manualDay].dy}）的行程：`;
  }

  const actions = stage.querySelector('.slot-actions');
  const btns = [];
  for (const opt of options) {
    if (opt.enabled === false) continue;
    if (mode === 'review' && opt.id === 'review_week') continue;
    const btn = document.createElement('button');
    btn.type = 'button';
    const isPrimary = opt.id === 'slot_stop' || opt.id === 'slot_commit' || opt.id === 'slot' || opt.id === 'commit_week';
    btn.className = `slot-btn${isPrimary ? ' slot-btn--primary' : ''}`;
    btn.dataset.slotOption = opt.id;
    btn.textContent = opt.text;
    btn.addEventListener('click', (event) => {
      event.stopPropagation();
      const sfxKind = opt.id === 'slot_stop'
        ? 'switch'
        : (opt.id === 'slot_commit' || opt.id === 'commit_week')
          ? 'commit'
          : 'confirm';
      playUiSe(sfxKind);
      chooseInteraction(menu, opt.id);
    });
    btns.push(btn);
  }
  actions.replaceChildren(...btns);
  stage.querySelector('.slot-piggy-pill span').textContent = `¥ ${Number(vars.m0 ?? 0)}`;
}

observeInteraction(render);

window.addEventListener('keydown', (event) => {
  if (event.key !== ' ' && event.key !== 'Enter') return;
  const state = readInteraction();
  const mode = detectMode(state.scene, state.options);
  if (mode === 'spin' && chooseInteraction(state.menu, 'slot_stop')) {
    playUiSe('switch');
    event.preventDefault();
  } else if (mode === 'result' && chooseInteraction(state.menu, 'slot_commit')) {
    playUiSe('commit');
    event.preventDefault();
  }
});
