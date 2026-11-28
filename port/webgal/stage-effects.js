// Phase 2 PS2 Visual & Presentation Effects Renderer
import { observeInteraction } from './interaction-runtime.js';

const UI_SCENES = new Set(['D_room.txt', 'D_out.txt', 'W_plan.txt', 'D_credits.txt']);
const NEUTRAL_TINT = 8421504; // 0x808080

const FACE_MOTION_CLASS = [
  'chobits-mini-bounce',
  'chobits-mini-shake',
  'chobits-mini-nod',
  'chobits-mini-slump',
  'chobits-mini-pop',
];

let faceCatalog = null;
let lastSeq = -1;
let lastScene = null;
let lastEnv = -1;
let lastZoom = 100;
let lastTint = NEUTRAL_TINT;

let envCanvas = null;
let envCtx = null;
let envRaf = null;
let envParticles = [];
let activeEnvMode = -1;
let rumbleActive = false;
let rumbleTimer = null;

let faceAnimTimer = null;
let faceAutoHideTimer = null;
let faceSpriteEl = null;

function ensureOverlay(id, tag = 'div', hostNode = null) {
  const root = hostNode || document.getElementById('root');
  if (!root) return null;
  let el = document.getElementById(id);
  if (!el || !el.isConnected) {
    el = document.createElement(tag);
    el.id = id;
    root.append(el);
  }
  return el;
}

function getStageContainer() {
  return (
    document.getElementById('MainStage_bg_MainContainer') ||
    document.getElementById('pixiContianer')
  );
}

function getMiniAvatarContainer() {
  return (
    document.getElementById('miniAvatar') ||
    document.querySelector('.miniAvatarContainer, [class*="miniAvatarContainer"]')
  );
}

function isUiBlocked(scene, blocked) {
  if (blocked || UI_SCENES.has(scene)) return true;
  if (document.querySelector('#videoContainer #playVideoElement')) return true;
  const cl = document.documentElement.classList;
  return (
    cl.contains('wake-active') ||
    cl.contains('room-hub-active') ||
    cl.contains('map-screen-active') ||
    cl.contains('shop-screen-active') ||
    cl.contains('slot-machine-active') ||
    cl.contains('chobits-video-active')
  );
}

function stopFaceSprite() {
  if (faceAnimTimer !== null) {
    clearTimeout(faceAnimTimer);
    faceAnimTimer = null;
  }
  if (faceAutoHideTimer !== null) {
    clearTimeout(faceAutoHideTimer);
    faceAutoHideTimer = null;
  }
  if (faceSpriteEl && faceSpriteEl.isConnected) {
    faceSpriteEl.remove();
  }
  for (const leftover of document.querySelectorAll('.chobits-face-ef-sprite')) {
    leftover.remove();
  }
  faceSpriteEl = null;
}

function showFaceEffectSprite(faceId, retries = 2) {
  stopFaceSprite();
  const fx = faceCatalog?.[Number(faceId)];
  if (!fx || !fx.frames?.length) return;
  const mini = getMiniAvatarContainer();
  const imgChild = mini?.querySelector('img:not(.chobits-face-ef-sprite)');
  const rect = imgChild?.getBoundingClientRect();
  if (!mini || !imgChild || !rect || rect.width < 12 || rect.height < 12) {
    if (retries > 0) {
      requestAnimationFrame(() => showFaceEffectSprite(faceId, retries - 1));
    }
    return;
  }

  const el = document.createElement('img');
  el.className = 'chobits-face-ef-sprite';
  el.dataset.faceEfId = String(faceId);
  el.alt = '';
  el.style.left = `${((64 + fx.dx) / 128) * 100}%`;
  el.style.top = `${((128 + fx.dy) / 128) * 100}%`;
  el.style.width = `${(fx.w / 128) * 100}%`;
  el.style.height = `${(fx.h / 128) * 100}%`;
  el.src = fx.frames[0].src;
  mini.append(el);
  faceSpriteEl = el;

  let frameIdx = 0;
  const stepFrame = () => {
    if (!faceSpriteEl || !faceSpriteEl.isConnected || !getMiniAvatarContainer()?.querySelector('img:not(.chobits-face-ef-sprite)')) {
      stopFaceSprite();
      return;
    }
    const frame = fx.frames[frameIdx];
    faceSpriteEl.src = frame.src;
    const delay = Math.max(60, Number(frame.ms ?? 180));
    if (frameIdx + 1 < fx.frames.length) {
      frameIdx += 1;
      faceAnimTimer = setTimeout(stepFrame, delay);
    } else if (fx.loop) {
      frameIdx = 0;
      faceAnimTimer = setTimeout(stepFrame, delay);
    } else {
      faceAutoHideTimer = setTimeout(stopFaceSprite, 2200);
    }
  };
  faceAnimTimer = setTimeout(stepFrame, Math.max(60, Number(fx.frames[0].ms ?? 180)));
  if (fx.loop) {
    faceAutoHideTimer = setTimeout(stopFaceSprite, 4500);
  }
}

function triggerMiniMotion(anmVal) {
  const mini = getMiniAvatarContainer();
  if (!mini || anmVal < 0) return;
  const cls = FACE_MOTION_CLASS[anmVal % FACE_MOTION_CLASS.length];
  mini.classList.remove(...FACE_MOTION_CLASS);
  void mini.offsetWidth;
  mini.classList.add(cls);
  mini.addEventListener('animationend', () => mini.classList.remove(cls), { once: true });
}

function triggerFadePulse(mode) {
  if (mode !== 1 && mode !== 2) return;
  const fade = ensureOverlay('chobits-fade-layer');
  if (!fade) return;
  fade.classList.remove('fade-black', 'fade-white');
  void fade.offsetWidth;
  fade.classList.add(mode === 2 ? 'fade-white' : 'fade-black');
  fade.addEventListener(
    'animationend',
    () => fade.classList.remove('fade-black', 'fade-white'),
    { once: true },
  );
}

function applyBgTransform(zoomPct) {
  const stage = getStageContainer();
  if (!stage) return;
  stage.classList.add('chobits-cam-stage');
  if (zoomPct > 100) {
    stage.style.transform = `scale(${(zoomPct / 100).toFixed(3)})`;
  } else {
    stage.style.transform = '';
  }
}

const CAM_CLASSES = [
  'chobits-cam-surprise',
  'chobits-cam-shake-light',
  'chobits-cam-shake-heavy',
  'chobits-cam-hop',
  'chobits-cam-walk',
  'chobits-cam-pan',
  'chobits-cam-rumble',
];

function getStageContainers() {
  return [
    document.getElementById('MainStage_bg_MainContainer'),
    document.getElementById('pixiContianer'),
  ].filter(Boolean);
}

function stopRumble() {
  if (rumbleTimer !== null) {
    clearTimeout(rumbleTimer);
    rumbleTimer = null;
  }
  rumbleActive = false;
  for (const el of getStageContainers()) {
    el.classList.remove('chobits-cam-rumble');
  }
}

function stopTransientEffects() {
  stopRumble();
  stopFaceSprite();
  for (const el of getStageContainers()) {
    el.classList.remove(...CAM_CLASSES);
  }
  const mini = getMiniAvatarContainer();
  if (mini) mini.classList.remove(...FACE_MOTION_CLASS);
  const fade = document.getElementById('chobits-fade-layer');
  if (fade) fade.classList.remove('fade-black', 'fade-white');
}

function triggerCamEffect(camVal, zoomPct) {
  const stage = getStageContainer();
  if (!stage) return;
  stage.classList.add('chobits-cam-stage');
  stage.classList.remove(...CAM_CLASSES);
  if (rumbleTimer !== null) {
    clearTimeout(rumbleTimer);
    rumbleTimer = null;
  }
  rumbleActive = false;

  if (camVal === 0) {
    applyBgTransform(100);
    return;
  }
  applyBgTransform(zoomPct);

  let cls = null;
  if (camVal === 3) cls = 'chobits-cam-surprise';
  else if (camVal >= 400 && camVal < 500) cls = (camVal - 400) >= 12 ? 'chobits-cam-shake-heavy' : 'chobits-cam-shake-light';
  else if (camVal === 7 || camVal === 8) cls = 'chobits-cam-pan';
  else if (camVal === 9) cls = 'chobits-cam-hop';
  else if (camVal === 10) cls = 'chobits-cam-walk';

  if (cls) {
    void stage.offsetWidth;
    stage.classList.add(cls);
    stage.addEventListener('animationend', () => stage.classList.remove(cls), { once: true });
  }
}

function triggerRumble() {
  stopRumble();
  rumbleActive = true;
  const stage = getStageContainer();
  if (stage) {
    stage.classList.add('chobits-cam-stage');
    void stage.offsetWidth;
    stage.classList.add('chobits-cam-rumble');
    stage.addEventListener('animationend', () => stopRumble(), { once: true });
  }
  rumbleTimer = setTimeout(stopRumble, 280);
  try {
    navigator.vibrate?.([30, 20, 40]);
  } catch {
    // ignore
  }
}

function applyTint(rgbVal) {
  const layer = ensureOverlay('chobits-tint-layer');
  if (!layer) return;
  if (rgbVal === NEUTRAL_TINT || !Number.isFinite(rgbVal) || rgbVal <= 0) {
    layer.style.opacity = '0';
    return;
  }
  const r = Math.min(255, Math.round(((rgbVal >> 16) & 0xFF) * 255 / 128));
  const g = Math.min(255, Math.round(((rgbVal >> 8) & 0xFF) * 255 / 128));
  const b = Math.min(255, Math.round((rgbVal & 0xFF) * 255 / 128));
  layer.style.backgroundColor = `rgb(${r}, ${g}, ${b})`;
  layer.style.opacity = '0.52';
}

function stopEnv() {
  if (envRaf !== null) {
    cancelAnimationFrame(envRaf);
    envRaf = null;
  }
  activeEnvMode = -1;
  envParticles = [];
  const layer = document.getElementById('chobits-env-layer');
  if (layer) {
    layer.className = '';
    if (envCtx && envCanvas) {
      envCtx.clearRect(0, 0, envCanvas.width, envCanvas.height);
    }
  }
}

function seedParticles(mode, w, h) {
  const count = mode === 1 ? 64 : mode === 5 ? 24 : mode === 10 ? 38 : mode === 4 ? 0 : mode === 6 ? 0 : 20;
  const list = [];
  for (let i = 0; i < count; i++) {
    list.push({
      x: Math.random() * w,
      y: Math.random() * h,
      vx: mode === 1 ? -1.4 : mode === 5 ? 0.55 + Math.random() * 0.7 : (Math.random() - 0.5) * 0.45,
      vy: mode === 1 ? 11 + Math.random() * 5 : mode === 5 ? 1.1 + Math.random() * 1.1 : mode === 10 ? 0.9 + Math.random() * 1.0 : -0.3 - Math.random() * 0.5,
      r: mode === 5 ? 4 + Math.random() * 4 : mode === 0 ? 18 + Math.random() * 24 : 2 + Math.random() * 3,
      a: 0.25 + Math.random() * 0.55,
      p: Math.random() * Math.PI * 2,
    });
  }
  return list;
}

function startEnv(mode) {
  if (mode < 0 || mode > 11) {
    stopEnv();
    return;
  }
  if (activeEnvMode === mode && envRaf !== null) return;
  stopEnv();
  const layer = ensureOverlay('chobits-env-layer');
  if (!layer) return;

  if (!envCanvas || !envCanvas.isConnected) {
    envCanvas = document.createElement('canvas');
    envCanvas.id = 'chobits-env-canvas';
    layer.replaceChildren(envCanvas);
    envCtx = envCanvas.getContext('2d');
  }
  const w = Math.max(640, layer.clientWidth || 1280);
  const h = Math.max(360, layer.clientHeight || 720);
  envCanvas.width = w;
  envCanvas.height = h;
  activeEnvMode = mode;

  layer.className = 'is-active';
  if (mode === 6) layer.classList.add('env-dwnbar');
  if (mode === 4) layer.classList.add('env-noise');

  envParticles = seedParticles(mode, w, h);
  if (mode === 6 || mode === 4) return;

  const drawFrame = () => {
    if (activeEnvMode !== mode || !envCtx || !envCanvas) return;
    envCtx.clearRect(0, 0, w, h);

    if (mode === 0) {
      // Soft diagonal sun flare bokeh
      const g = envCtx.createRadialGradient(w * 0.22, h * 0.16, 12, w * 0.22, h * 0.16, w * 0.42);
      g.addColorStop(0, 'rgba(255, 246, 210, 0.28)');
      g.addColorStop(1, 'rgba(255, 246, 210, 0)');
      envCtx.fillStyle = g;
      envCtx.fillRect(0, 0, w, h);
    }

    for (const pt of envParticles) {
      pt.x += pt.vx;
      pt.y += pt.vy;
      pt.p += 0.04;
      if (pt.y > h + 16) { pt.y = -12; pt.x = Math.random() * w; }
      if (pt.y < -16) { pt.y = h + 12; pt.x = Math.random() * w; }
      if (pt.x < -16) pt.x = w + 12;
      if (pt.x > w + 16) pt.x = -12;

      if (mode === 1) {
        envCtx.strokeStyle = `rgba(210, 228, 255, ${pt.a * 0.7})`;
        envCtx.lineWidth = 1.3;
        envCtx.beginPath();
        envCtx.moveTo(pt.x, pt.y);
        envCtx.lineTo(pt.x - 4, pt.y + 18);
        envCtx.stroke();
      } else if (mode === 5) {
        envCtx.save();
        envCtx.translate(pt.x, pt.y);
        envCtx.rotate(pt.p);
        envCtx.fillStyle = `rgba(255, 196, 218, ${pt.a * 0.85})`;
        envCtx.beginPath();
        envCtx.ellipse(0, 0, pt.r, pt.r * 0.55, 0, 0, Math.PI * 2);
        envCtx.fill();
        envCtx.restore();
      } else if (mode === 2 || mode === 3 || mode === 7 || mode === 11) {
        envCtx.fillStyle = `rgba(255, 255, 255, ${pt.a * 0.16})`;
        envCtx.beginPath();
        envCtx.arc(pt.x, pt.y, pt.r * 4.5, 0, Math.PI * 2);
        envCtx.fill();
      } else {
        envCtx.fillStyle = `rgba(255, 248, 225, ${pt.a * 0.65})`;
        envCtx.beginPath();
        envCtx.arc(pt.x, pt.y, pt.r * 0.7, 0, Math.PI * 2);
        envCtx.fill();
      }
    }
    envRaf = requestAnimationFrame(drawFrame);
  };
  envRaf = requestAnimationFrame(drawFrame);
}

function update({ scene, vars, blocked }) {
  if (scene !== lastScene) {
    lastScene = scene;
    stopTransientEffects();
  }
  if (isUiBlocked(scene, blocked)) {
    stopEnv();
    stopTransientEffects();
    applyTint(NEUTRAL_TINT);
    applyBgTransform(100);
    return;
  }

  const seq = Number(vars?.fxSeq ?? 0);
  const env = Number(vars?.fxEnv ?? -1);
  const face = Number(vars?.fxFace ?? -1);
  const faceAnm = Number(vars?.fxFaceAnm ?? -1);
  const fade = Number(vars?.fxFade ?? 0);
  const cam = Number(vars?.fxCam ?? 0);
  const zoom = Number(vars?.fxBgZoom ?? 100);
  const tint = Number(vars?.fxTint ?? NEUTRAL_TINT);
  const rumble = Number(vars?.fxRumble ?? 0);

  if (env !== lastEnv || activeEnvMode !== env) {
    lastEnv = env;
    startEnv(env);
  }
  if (tint !== lastTint) {
    lastTint = tint;
    applyTint(tint);
  }
  if (zoom !== lastZoom) {
    lastZoom = zoom;
    applyBgTransform(zoom);
  }

  if (seq !== lastSeq) {
    const firstSync = lastSeq === -1;
    lastSeq = seq;
    if (!firstSync) {
      if (face >= 0 && face < 19) {
        showFaceEffectSprite(face);
      }
      if (faceAnm >= 0) {
        triggerMiniMotion(faceAnm);
      }
      if (fade > 0) {
        triggerFadePulse(fade);
      }
      if (cam !== 0) {
        triggerCamEffect(cam, zoom);
      }
      if (rumble > 0) {
        triggerRumble();
      }
    }
  }
}

async function init() {
  try {
    const resp = await fetch('./game/ui/face-effects.json');
    if (resp.ok) {
      const json = await resp.json();
      faceCatalog = {};
      for (const fx of json.effects || []) {
        faceCatalog[Number(fx.id)] = fx;
      }
    }
  } catch (err) {
    console.warn('face-effects.json load failed', err);
  }
  window.__chobitsBeforeStageRestore = () => {
    stopTransientEffects();
    lastSeq = -1;
    lastScene = null;
  };
  observeInteraction(update);

  window.inspectStageEffects = () => ({
    env: activeEnvMode,
    faceEfVisible: Boolean(faceSpriteEl && faceSpriteEl.isConnected),
    faceEfId: faceSpriteEl?.dataset?.faceEfId ?? null,
    tintOpacity: document.getElementById('chobits-tint-layer')?.style?.opacity ?? '0',
    zoom: lastZoom,
    seq: lastSeq,
    rumble: rumbleActive,
  });
}

init();
