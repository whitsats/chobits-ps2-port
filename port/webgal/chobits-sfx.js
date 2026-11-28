// PS2 (SLPM-65255) native UI SetSE sound effects & Bank 17 UI voice playback
import { readInteraction } from './interaction-runtime.js';

const SE_FILES = {
  touch: './game/vocal/se/se_00_00_00.ogg',
  hotspot: './game/vocal/se/se_00_00_01.ogg',
  cursor: './game/vocal/se/se_00_00_02.ogg',
  titleConfirm: './game/vocal/se/se_00_00_03.ogg',
  cancel: './game/vocal/se/se_00_00_04.ogg',
  confirm: './game/vocal/se/se_00_00_05.ogg',
  switch: './game/vocal/se/se_00_00_06.ogg',
  open: './game/vocal/se/se_00_00_08.ogg',
  chime: './game/vocal/se/se_00_00_09.ogg',
  tick: './game/vocal/se/se_00_00_0a.ogg',
  commit: './game/vocal/se/se_00_00_0c.ogg',
  hover: './game/vocal/se/se_00_00_0d.ogg',
  jump: './game/vocal/se/se_00_00_0e.ogg',
  orb: './game/vocal/se/se_00_00_0f.ogg',
};

const LAST_PLAYED_AT = new Map();
const SE_POOL = new Map();
let activeVoiceAudio = null;
let voiceQueueToken = 0;

const sfxStats = {
  lastSe: null,
  lastVoice: null,
  sePlays: 0,
  voicePlays: 0,
};

function isMuted() {
  return document.documentElement.classList.contains('chobits-audio-muted');
}

function getVolumeConfig() {
  try {
    const info = typeof window.inspectWebGAL === 'function' ? window.inspectWebGAL() : null;
    const opt = info?.user?.userData?.optionData ?? {};
    const main = (Number(opt.volumeMain ?? 100) || 0) / 100;
    const se = (Number(opt.seVolume ?? 100) || 0) / 100;
    const uiSe = (Number(opt.uiSeVolume ?? 50) || 0) / 100;
    const vocal = (Number(opt.vocalVolume ?? 100) || 0) / 100;
    return {
      se: Math.max(0, Math.min(1, main * Math.max(se, uiSe) * 0.85)),
      vocal: Math.max(0, Math.min(1, main * vocal)),
    };
  } catch {
    return { se: 0.72, vocal: 0.85 };
  }
}

export function playUiSe(kind, minIntervalMs = 0) {
  const src = SE_FILES[kind];
  if (!src || isMuted()) return false;
  const now = performance.now();
  if (minIntervalMs > 0) {
    const prev = LAST_PLAYED_AT.get(kind) ?? -Infinity;
    if (now - prev < minIntervalMs) return false;
  }
  LAST_PLAYED_AT.set(kind, now);

  const vol = getVolumeConfig().se;
  if (vol <= 0.005) return false;

  try {
    let audio = SE_POOL.get(kind);
    if (!audio) {
      audio = new Audio(src);
      audio.preload = 'auto';
      SE_POOL.set(kind, audio);
    }
    audio.volume = vol;
    audio.currentTime = 0;
    audio.play()?.catch?.(() => {});
    sfxStats.lastSe = kind;
    sfxStats.sePlays += 1;
    return true;
  } catch {
    return false;
  }
}

export function stopUiVoice() {
  voiceQueueToken += 1;
  if (activeVoiceAudio) {
    try {
      activeVoiceAudio.pause();
      activeVoiceAudio.currentTime = 0;
    } catch {
      // ignore
    }
    activeVoiceAudio = null;
  }
}

function uiVoiceSrc(clipId) {
  return `./game/vocal/v_17_${String(clipId).padStart(4, '0')}.ogg`;
}

export function playUiVoiceQueue(clipIds) {
  const queue = (Array.isArray(clipIds) ? clipIds : [clipIds]).filter((id) => Number.isInteger(id) && id >= 0);
  if (queue.length === 0 || isMuted()) return false;
  const vol = getVolumeConfig().vocal;
  if (vol <= 0.005) return false;

  stopUiVoice();
  const token = voiceQueueToken;

  const playNext = (idx) => {
    if (token !== voiceQueueToken || idx >= queue.length || isMuted()) {
      if (token === voiceQueueToken) activeVoiceAudio = null;
      return;
    }
    const clipId = queue[idx];
    const src = uiVoiceSrc(clipId);
    try {
      const audio = new Audio(src);
      audio.volume = getVolumeConfig().vocal;
      activeVoiceAudio = audio;
      sfxStats.lastVoice = `v_17_${String(clipId).padStart(4, '0')}.ogg`;
      sfxStats.voicePlays += 1;
      audio.addEventListener('ended', () => playNext(idx + 1), { once: true });
      audio.addEventListener('error', () => playNext(idx + 1), { once: true });
      const p = audio.play();
      if (p && typeof p.catch === 'function') {
        p.catch(() => {
          if (token === voiceQueueToken) activeVoiceAudio = null;
        });
      }
    } catch {
      playNext(idx + 1);
    }
  };

  playNext(0);
  return true;
}

export function computeSlotBonusVoiceClips(vars) {
  const best = Number(vars?.slotBest ?? 0);
  const chis = Number(vars?.slotChis ?? 0);
  const hasMatch = best >= 4;
  const hasChi = chis >= 3;
  const clips = [];
  if (hasMatch) clips.push(Math.min(13, 10 + (best - 4)));
  if (hasMatch && hasChi) clips.push(21 + ((best + chis) % 3));
  if (hasChi) clips.push(Math.min(20, 16 + (chis - 3)));
  return clips;
}

export function isUiAudioActive() {
  const state = readInteraction();
  return Boolean(state?.scene);
}

window.inspectChobitsSfx = () => ({ ...sfxStats });
