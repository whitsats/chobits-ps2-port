// Only the published interaction scenes changed statement positions. Native
// choice destinations and legacy slot captions identify their playable states.
export const SAVE_VERSION = 1;

function targets(sentence) {
  return [...sentence.content.matchAll(/:([a-z]\w*)\s*(?=\||$)/gi)].map(match => match[1]);
}

function migrateSlot(stage, scene, caption, types) {
  const vars = stage.GameVar;
  const day = Number(vars?.slotDay);
  if (!Number.isInteger(day) || day < 0 || day > 7) return;
  const settled = /^转轮结算[：:]/.test(caption);
  if (settled && day !== 7) return;
  if (!settled && !/^(转轮第 |第 \d+ 格停在)/.test(caption)) return;

  const next = settled ? 'slot_result' : day < 7 ? 'slot_resume' : 'slot_settle';
  const index = scene.sentenceList.findIndex(sentence =>
    sentence.command === types.label && sentence.content === next);
  if (index < 0) return;

  if (!settled) {
    const counts = new Map();
    let best = 0;
    let chis = 0;
    for (let i = 0; i < day; i++) {
      const act = Number(vars['a' + i]);
      if (!([1, 2, 4, 6].includes(act))) return;
      const n = (counts.get(act) || 0) + 1;
      counts.set(act, n);
      best = Math.max(best, n);
      chis += Number(vars['cb' + i] ?? 0);
    }
    Object.assign(vars, { slotBest: best, slotChis: chis, slotCnt: 0, slotChi: 0 });
  }

  stage.PerformList = stage.PerformList.filter(perform =>
    perform.script.command !== types.choose && perform.script.command !== types.say);
  return { index, resume: true };
}

export function migrateInteractionSave(snapshot, stage, scene, types) {
  if (snapshot.chobitsSaveVersion !== undefined) return;
  const file = snapshot.sceneUrl.split('/').pop();
  const list = stage.PerformList;
  if (!Array.isArray(list)) return;
  if (file === 'W_plan.txt') return migrateSlot(stage, scene, stage.showText ?? '', types);
  if (file === 'D_finish.txt' && stage.showText?.startsWith('一年过去了')) {
    stage.PerformList = list.filter(perform => perform.script.command !== types.say);
    return { index: 0, resume: true };
  }
  if (file !== 'D_room.txt' && file !== 'L_S_01_0401_00.txt') return;

  const currentChoice = list.find(perform => perform.script.command === types.choose);
  if (currentChoice) {
    const marker = targets(currentChoice.script).find(id =>
      /^(end|touch0|icon900|icon904|roomhit0|rh[0-2]_0|click_face)$/.test(id));
    if (marker) {
      const index = scene.sentenceList.findIndex(sentence =>
        sentence.command === types.choose && targets(sentence).includes(marker));
      if (index >= 0) {
        currentChoice.script = structuredClone(scene.sentenceList[index]);
        return { index: index + 1, resume: false };
      }
    }
  }

  // Displayed captions on the unchanged part of the open-game script can
  // relocate without rewinding or replaying their state changes.
  const caption = list.findLast(perform => perform.script.command === types.say)?.script.content;
  if (!caption) return;
  const matches = scene.sentenceList.flatMap((sentence, index) =>
    sentence.command === types.say && sentence.content === caption ? [index] : []);
  if (matches.length === 1) return { index: matches[0] + 1, resume: false };
}

export async function migrateInteractionReturns(snapshot, stage, stack, loadScene, label) {
  if (snapshot.chobitsSaveVersion !== undefined) return;
  const file = snapshot.sceneUrl.split('/').pop();
  const vars = stage.GameVar ?? {};
  let parent;
  let destination;

  if (file === 'L_S_01_0401_16A.txt') {
    parent = 'L_S_01_0401_00.txt';
    destination = 'explore_start';
  } else if (file.startsWith('L_S_05_')) {
    parent = 'D_room.txt';
    const area = Number(vars.roomHotspotArea);
    if (area >= 1 && area <= 3) destination = 'roomhit' + (area - 1);
    else if (vars.inRoomTouch === 1 || vars.inRoomTouch === undefined) destination = 'touch';
  } else if (file.startsWith('L_S_06_') && vars.lastIcon >= 900 && vars.inRoomTouch === undefined) {
    parent = 'D_room.txt';
    destination = 'icons';
  }
  if (!destination) return;

  let frame = stack.findLast(entry => entry.sceneUrl?.endsWith('/' + parent));
  // One interim build restarted the room with a tail jump and could save
  // reactions without a caller. Its explicit touch-mode flag is the evidence.
  if (!frame && parent === 'D_room.txt' && !stack.length && vars.inRoomTouch === 1) {
    const sceneUrl = new URL(parent, new URL(snapshot.sceneUrl, location.href)).href;
    frame = { sceneName: parent, sceneUrl, locals: {} };
  }
  if (!frame) return;
  const scene = await loadScene(frame.sceneUrl, frame.sceneName);
  const index = scene.sentenceList.findIndex(sentence =>
    sentence.command === label && sentence.content === destination);
  if (index < 0) return;
  frame.continueLine = index;
  if (!stack.includes(frame)) stack.push(frame);
}
