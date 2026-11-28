// The bundle supplies WebGAL's own choice lifecycle and stage subscriptions.
// Views use script destinations as IDs and never dispatch synthetic DOM clicks.
let engine;
let active;
let pending = false;
const listeners = new Set();

function notify() {
  if (pending) return;
  pending = true;
  queueMicrotask(() => {
    pending = false;
    const state = readInteraction();
    for (const render of listeners) render(state);
  });
}

export function installInteractionEngine(adapter) {
  engine = adapter;
  adapter.subscribe(notify);
  notify();
  return {
    open(id, options, activate) {
      active = { id, options, activate };
      notify();
    },
    close(id) {
      if (active?.id !== id) return;
      active = undefined;
      notify();
    },
  };
}

export function readInteraction() {
  const state = engine?.read();
  if (!state) return { vars: {}, options: [] };
  const menu = state.blocked ? undefined : active;
  return {
    ...state,
    menu: menu?.id,
    options: menu?.options() ?? [],
  };
}

export function observeInteraction(render) {
  listeners.add(render);
  render(readInteraction());
}

export function chooseInteraction(menu, id) {
  if (menu === undefined || active?.id !== menu || engine.read().blocked) return false;
  return active.activate(id);
}

export function figureBox() {
  return engine?.figureBox()?.box;
}

export function waitForFigure() {
  return engine?.waitForFigure();
}
