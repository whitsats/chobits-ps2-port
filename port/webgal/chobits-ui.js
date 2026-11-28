// Chobits WebGAL bottom dock enhancements, mobile collapse drawer, audio mute,
// stage inspector shortcut, and Chobits status/weekly schedule modal.
import { playUiSe, playUiVoiceQueue } from './chobits-sfx.js';

const TIME_LABELS = ['清晨', '傍晚', '夜晚'];
const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日'];
const ACT_LABELS = {
  1: '打工',
  2: '补习班',
  3: '工＋补',
  4: '外出',
  5: '小唧外出',
  6: '休息',
  7: '考试',
};

const CORE_PARAMS = [
  ['p0', '秀树学力', 1024, 'growth'],
  ['p8', '触摸亲密', 1024, 'growth'],
  ['p6', '情感心动', 1024, 'growth'],
  ['p7', '小唧打工', 1024, 'growth'],
  ['p15', '打工干劲', 1024, 'growth'],
  ['p2', '日常自习', 1024, 'growth'],
  ['s5c', '疲劳度', 400, 'fatigue'],
  ['s5e', '精力余量', 400, 'stamina'],
];

const CHI_TRAITS = [
  ['p9', '日常'],
  ['p10', '知性'],
  ['p11', '创作'],
  ['p12', '治愈'],
  ['p13', '好奇心'],
  ['p14', '活泼 / 酷冷'],
];

const CHARACTER_BONDS = [
  ['p1', '日比谷千岁', 'face043.png', 1024],
  ['p3', '大村裕美', 'face122.png', 1024],
  ['p4', '新保弘', 'face094.png', 1024],
  ['p5', '国分寺稔', 'face050.png', 1024],
];

const HEART_SVG = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20.6l-1.45-1.32C5.4 14.56 2 11.48 2 7.7 2 4.62 4.42 2.2 7.5 2.2c1.74 0 3.41.81 4.5 2.09C13.09 3.01 14.76 2.2 16.5 2.2 19.58 2.2 22 4.62 22 7.7c0 3.78-3.4 6.86-8.55 11.59L12 20.6z"/></svg>';

function describeGauge(raw, maxVal, kind = 'growth') {
  const ratio = Math.max(0, Math.min(1, Number(raw || 0) / maxVal));
  const filled = Math.max(0, Math.min(10, Math.round(ratio * 10)));
  if (kind === 'fatigue') {
    const label = ratio < 0.15 ? '轻松' : ratio < 0.35 ? '略累' : ratio < 0.65 ? '疲惫' : '急需休息';
    return { filled, label };
  }
  if (kind === 'stamina') {
    const label = ratio >= 0.75 ? '充沛' : ratio >= 0.45 ? '良好' : ratio >= 0.2 ? '适中' : '乏力';
    return { filled, label };
  }
  const label = ratio <= 0.01 ? '未启' : ratio < 0.15 ? '初萌' : ratio < 0.35 ? '起步' : ratio < 0.6 ? '成长' : ratio < 0.85 ? '出众' : '圆满';
  return { filled, label };
}

function describeBond(raw, maxVal = 1024) {
  const ratio = Math.max(0, Math.min(1, Number(raw || 0) / maxVal));
  const hearts = Math.max(0, Math.min(5, Math.round(ratio * 5)));
  const stage = ratio <= 0.01 ? '初识' : ratio < 0.2 ? '熟络' : ratio < 0.45 ? '友好' : ratio < 0.7 ? '亲近' : ratio < 0.9 ? '信赖' : '挚友';
  return { hearts, stage };
}

const ENDING_LIST = [
  [0, 'あ～ん（喂饭）'],
  [1, '歌姫（歌姬）'],
  [2, '料理の電脳人'],
  [3, 'ノーベル物理学賞'],
  [4, '明鏡止水'],
  [5, 'マッスルＮｏ１！'],
  [6, '僕の先生（我的老师）'],
  [7, 'ショータイム！'],
  [8, 'ハッピーウェディング'],
  [9, '看板娘（招牌娘）'],
  [10, 'みんなでおめざ体操'],
  [11, '２人の時間（二人时光）'],
  [12, 'ちぃもお手伝い'],
  [13, '遠い街（遥远街道）'],
  [14, '田舎の暮らし（乡下生活）'],
  [15, '主线结局（11月14日）'],
];

let globalMuted = false;
let mobileCollapsed = true;
let statusDialog = null;

function isMobileViewport() {
  return (
    document.documentElement.classList.contains('is-mobile-device') ||
    Boolean(document.body?.classList.contains('is-mobile-device')) ||
    Boolean(window.__WEBGAL_DEVICE_INFO__?.isMobile)
  );
}

function applyAudioMute(muted) {
  globalMuted = muted;
  document.documentElement.classList.toggle('chobits-audio-muted', muted);
  for (const el of document.querySelectorAll('audio, video')) {
    if (!muted && el.dataset.chobitsPrevMuted === '1') {
      el.muted = false;
      delete el.dataset.chobitsPrevMuted;
    } else if (muted) {
      if (!el.muted) el.dataset.chobitsPrevMuted = '1';
      el.muted = true;
    }
  }
  for (const btn of document.querySelectorAll('[data-chobits-action="mute"]')) {
    btn.classList.toggle('is-active', muted);
    const label = btn.querySelector('.chobits-dock-label');
    if (label) label.textContent = muted ? '恢复' : '静音';
    btn.setAttribute('aria-pressed', String(muted));
  }
}

// Keep newly mounted audio elements muted while global mute is active.
new MutationObserver(() => {
  if (!globalMuted) return;
  for (const el of document.querySelectorAll('audio, video')) {
    if (!el.muted) {
      el.dataset.chobitsPrevMuted = '1';
      el.muted = true;
    }
  }
}).observe(document.documentElement, { childList: true, subtree: true });

function ensureStatusDialog() {
  if (statusDialog && statusDialog.isConnected) return statusDialog;
  const dlg = document.createElement('dialog');
  dlg.id = 'chobits-status-modal';
  dlg.className = 'chobits-status-dialog';
  dlg.setAttribute('aria-labelledby', 'chobits-status-heading');
  dlg.addEventListener('keydown', (e) => e.stopPropagation());
  dlg.addEventListener('wheel', (e) => e.stopPropagation(), { passive: true });
  dlg.addEventListener('click', (e) => {
    e.stopPropagation();
    if (e.target === dlg) dlg.close();
  });
  document.body.append(dlg);
  statusDialog = dlg;
  return dlg;
}

function renderStatusModal() {
  const dlg = ensureStatusDialog();
  const info = typeof window.inspectWebGAL === 'function' ? window.inspectWebGAL() : null;
  const vars = info?.state?.GameVar ?? {};
  const userData = info?.user?.userData ?? {};
  const globalVars = userData.globalGameVar ?? {};
  const cgCount = Array.isArray(userData.appreciationData?.cg) ? userData.appreciationData.cg.length : 0;

  const pmo = vars.pmo ?? 4;
  const dy = vars.dy ?? 1;
  const wdn = vars.wdn ?? WEEKDAYS[Number(vars.wd ?? 0)] ?? '一';
  const tc = Math.max(0, Math.min(2, Number(vars.tc ?? 0)));
  const moneyHideki = Number(vars.m0 ?? 0);
  const moneyChi = Number(vars.m1 ?? 0);
  const money = moneyHideki + moneyChi;
  const currentWd = Number(vars.wd ?? 0);

  const unlockedSet = new Set();
  for (const [id] of ENDING_LIST) {
    if (Number(globalVars[`endingSeen${id}`] ?? vars[`endingSeen${id}`] ?? 0) === 1) {
      unlockedSet.add(id);
    }
  }

  const bondCardsHtml = CHARACTER_BONDS.map(([key, name, face, maxVal]) => {
    const { hearts, stage } = describeBond(vars[key] ?? 0, maxVal);
    const heartsHtml = Array.from({ length: 5 }, (_, idx) => (
      `<span class="chobits-heart${idx < hearts ? ' is-filled' : ''}">${HEART_SVG}</span>`
    )).join('');
    return `
      <div class="chobits-bond-card" data-stat="${key}">
        <img src="./game/figure/${face}" alt="${name}" loading="lazy">
        <div class="chobits-bond-card__meta">
          <div class="chobits-bond-card__head">
            <span class="chobits-bond-card__name">${name}</span>
            <span class="chobits-bond-card__stage">${stage}</span>
          </div>
          <div class="chobits-hearts" aria-label="${name} ${stage}">${heartsHtml}</div>
        </div>
      </div>
    `;
  }).join('');

  const meterHtml = (items) => items.map(([key, label, maxVal = 1024, kind = 'growth']) => {
    const { filled, label: tierLabel } = describeGauge(vars[key] ?? 0, maxVal, kind);
    const segs = Array.from({ length: 10 }, (_, idx) => (
      `<i class="chobits-seg${idx < filled ? ' is-filled' : ''}"></i>`
    )).join('');
    return `
      <div class="chobits-meter-row" data-stat="${key}" data-kind="${kind}">
        <div class="chobits-meter-row__top">
          <span>${label}</span>
          <span class="chobits-meter-tier">${tierLabel}</span>
        </div>
        <div class="chobits-seg-bar chobits-seg-bar--${kind}" aria-label="${label} ${tierLabel}">${segs}</div>
      </div>
    `;
  }).join('');

  const weekHtml = WEEKDAYS.map((dayName, idx) => {
    const act = Number(vars[`a${idx}`] ?? 0);
    const actLabel = ACT_LABELS[act] ?? '待定';
    const todayCls = idx === currentWd ? ' is-today' : '';
    return `
      <div class="chobits-week-cell${todayCls}">
        <span class="chobits-week-cell__day">周${dayName}</span>
        <span class="chobits-week-cell__act">${actLabel}</span>
      </div>
    `;
  }).join('');

  const endingHtml = ENDING_LIST.map(([id, title]) => {
    const unlocked = unlockedSet.has(id);
    return `
      <div class="chobits-ending-item${unlocked ? ' is-unlocked' : ''}">
        <span>${unlocked ? '★' : '☆'}</span>
        <span>${unlocked ? title : '未解锁（???）'}</span>
      </div>
    `;
  }).join('');

  dlg.innerHTML = `
    <header class="chobits-status__header">
      <div class="chobits-status__title-wrap">
        <h2 id="chobits-status-heading">日常状态总览</h2>
        <span class="chobits-status__pill">${pmo}月${dy}日 · 周${wdn} · ${TIME_LABELS[tc]}</span>
        <span class="chobits-status__pill chobits-status__pill--money">¥ ${money}${moneyChi > 0 ? `（含小唧 ¥ ${moneyChi}）` : ''}</span>
        <span class="chobits-status__pill">结局 ${unlockedSet.size}/16 · CG ${cgCount}</span>
      </div>
      <button type="button" class="chobits-status__close" data-close>返回剧情</button>
    </header>
    <div class="chobits-status__body">
      <div class="chobits-status__stack">
        <section class="chobits-status__section">
          <h3>核心养成数值</h3>
          <div class="chobits-meter-list">${meterHtml(CORE_PARAMS)}</div>
        </section>
        <section class="chobits-status__section">
          <h3>人物羁绊好感</h3>
          <div class="chobits-bond-grid">${bondCardsHtml}</div>
        </section>
      </div>
      <div class="chobits-status__stack">
        <section class="chobits-status__section">
          <h3>小唧六维性格</h3>
          <div class="chobits-meter-list">${meterHtml(CHI_TRAITS)}</div>
        </section>
        <section class="chobits-status__section">
          <h3>本周日程（第 ${Number(vars.wk ?? 0) + 1} 周）· 外出提示</h3>
          <div class="chobits-week-row">${weekHtml}</div>
          <p style="margin:8px 0 0;font-size:12px;color:#435c88;line-height:1.5;">
            城镇 26 地点地图会在每周日夜晚「排期界面」安排『外出溜达』后的次日起自动开启；第 3 天（4/3）起也可在房间顶部「贵重物品」菜单使用『去稔家的地图』。
          </p>
        </section>
        <section class="chobits-status__section">
          <h3>结局收集</h3>
          <div class="chobits-ending-grid">${endingHtml}</div>
        </section>
      </div>
    </div>
  `;

  dlg.querySelector('[data-close]').addEventListener('click', (e) => {
    e.stopPropagation();
    dlg.close();
  });
  if (!dlg.open) dlg.showModal();
}

function makeDockButton({ action, label, iconSvg, pressed = false }) {
  const btn = document.createElement('button');
  btn.type = 'button';
  btn.className = 'chobits-dock-btn';
  btn.dataset.chobitsAction = action;
  btn.setAttribute('aria-label', label);
  if (action === 'mute') btn.setAttribute('aria-pressed', String(pressed));
  btn.innerHTML = `${iconSvg}<span class="chobits-dock-label">${label}</span>`;
  btn.addEventListener('click', (event) => {
    event.stopPropagation();
    if (action === 'status') {
      renderStatusModal();
    } else if (action === 'inspect') {
      window.openChobitsSceneInspector?.();
    } else if (action === 'mute') {
      applyAudioMute(!globalMuted);
    }
  });
  return btn;
}

const ICONS = {
  status: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20V10"/><path d="M10 20V4"/><path d="M16 20v-7"/><path d="M22 20H2"/></svg>',
  inspect: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><circle cx="11" cy="11" r="7"/><path d="m21 21-4.3-4.3"/><path d="M11 8v6"/><path d="M8 11h6"/></svg>',
  mute: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><polygon points="11 5 6 9 2 9 2 15 6 15 11 19 11 5"/><path d="M15.5 8.5a5 5 0 0 1 0 7"/></svg>',
  menu: '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><line x1="4" y1="7" x2="20" y2="7"/><line x1="4" y1="12" x2="20" y2="12"/><line x1="4" y1="17" x2="20" y2="17"/></svg>',
};

function enhanceDock(dock) {
  if (!dock || dock.dataset.chobitsEnhanced === '1') return;
  dock.dataset.chobitsEnhanced = '1';

  const extra = document.createElement('div');
  extra.className = 'chobits-dock-extra';
  extra.append(
    makeDockButton({ action: 'status', label: '状态', iconSvg: ICONS.status }),
    makeDockButton({ action: 'inspect', label: '看图', iconSvg: ICONS.inspect }),
    makeDockButton({ action: 'mute', label: globalMuted ? '恢复' : '静音', iconSvg: ICONS.mute, pressed: globalMuted }),
  );

  // Append extra group after React's native children to keep React fiber child indices intact.
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'chobits-dock-toggle';
  const syncToggle = () => {
    const collapsed = isMobileViewport() && mobileCollapsed;
    dock.dataset.dockCollapsed = String(collapsed);
    toggle.setAttribute('aria-expanded', String(!collapsed));
    toggle.innerHTML = `${ICONS.menu}<span>${collapsed ? '菜单' : '收起'}</span>`;
  };
  toggle.addEventListener('click', (event) => {
    event.stopPropagation();
    mobileCollapsed = !mobileCollapsed;
    syncToggle();
  });

  dock.append(extra, toggle);
  syncToggle();
  if (globalMuted) applyAudioMute(true);
}

function scanAndEnhance() {
  for (const dock of document.querySelectorAll('[class*="_main_12ncj_1"]')) {
    enhanceDock(dock);
  }
  bindTitleAudio();
}

let titleVoiceSessionPlayed = false;
function playAlternatingTitleVoice() {
  if (titleVoiceSessionPlayed) return;
  titleVoiceSessionPlayed = true;
  let nextIdx = 0;
  try {
    nextIdx = Number(localStorage.getItem('chobits_title_voice_idx') || 0) % 2;
    localStorage.setItem('chobits_title_voice_idx', String((nextIdx + 1) % 2));
  } catch {
    nextIdx = 0;
  }
  playUiVoiceQueue([nextIdx]);
}

function bindTitleAudio() {
  const titleRoot = document.querySelector('#root [class*="_Title_main_"]');
  if (titleRoot && titleRoot.dataset.chobitsAudioBound !== '1') {
    titleRoot.dataset.chobitsAudioBound = '1';
    for (const btn of titleRoot.querySelectorAll('[class*="_Title_button_"]')) {
      if (btn.dataset.chobitsSeBound === '1') continue;
      btn.dataset.chobitsSeBound = '1';
      btn.addEventListener('click', () => playUiSe('titleConfirm'));
    }
    const landingVisible = document.querySelector('.html-body__title-enter')?.style.display === 'block';
    if (!landingVisible) {
      playAlternatingTitleVoice();
    }
  }
}

document.querySelector('.html-body__title-enter')?.addEventListener('click', () => {
  playUiSe('titleConfirm');
  playAlternatingTitleVoice();
});

const root = document.getElementById('root');
if (root) {
  new MutationObserver(scanAndEnhance).observe(root, { childList: true, subtree: true });
}
if (document.body) {
  new MutationObserver(scanAndEnhance).observe(document.body, { childList: true });
}
scanAndEnhance();
window.addEventListener('resize', () => {
  for (const dock of document.querySelectorAll('[class*="_main_12ncj_1"]')) {
    const toggle = dock.querySelector('.chobits-dock-toggle');
    if (toggle) {
      const collapsed = isMobileViewport() && mobileCollapsed;
      dock.dataset.dockCollapsed = String(collapsed);
      toggle.setAttribute('aria-expanded', String(!collapsed));
      toggle.innerHTML = `${ICONS.menu}<span>${collapsed ? '菜单' : '收起'}</span>`;
    }
  }
});
window.openChobitsStatus = renderStatusModal;
