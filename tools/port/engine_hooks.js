// Inserted into the pinned WebGAL entry by tools.port.engine.
import { installInteractionEngine } from "../interaction-runtime.js";
import { migrateInteractionReturns, migrateInteractionSave, SAVE_VERSION } from "../save-migration.js";

const chobitsInteraction = installInteractionEngine({
  subscribe(notify) {
    K.subscribe(notify);
    ke.subscribe(notify);
  },
  read() {
    const sceneData = R.sceneManager.sceneData;
    const gui = ke.getState().GUI;
    return {
      scene: sceneData.currentScene.sceneUrl?.split("/").pop(),
      vars: K.getCalculationStageState().GameVar,
      blocked: gui.showTitle || gui.showMenuPanel || gui.showBacklog || gui.showFlowchart ||
        gui.showExtra || gui.showGlobalDialog || gui.showPanicOverlay || gui.showMangaReader,
    };
  },
  figureBox() {
    return R.gameplay.pixiStage?.queryTargetReferenceBox("fig-center");
  },
  waitForFigure() {
    return R.gameplay.pixiStage?.waitForTargetReferenceBox("fig-center", 1500);
  },
});

function activateChobitsChoice(option) {
  if (R.sceneManager.lockSceneWrite || !option) return false;
  qC().playSeClick();
  R.gameplay.performController.unmountPerform("choose");
  I5(option);
  return true;
}

function attachChobitsVideoBackdrop(video, host) {
  if (!video || !host) return () => {};
  let canvas = [...host.children].find(el => el.classList?.contains("chobits-video-ambilight"));
  if (!canvas) {
    canvas = document.createElement("canvas");
    canvas.className = "chobits-video-ambilight";
    canvas.width = 160;
    canvas.height = 120;
    canvas.setAttribute("aria-hidden", "true");
    host.prepend(canvas);
  }
  const ctx = canvas.getContext("2d", { alpha: false });
  const wideHint = /\/(opening|movie_0935)\.mp4(?:$|[?#])/i.test(video.currentSrc || video.getAttribute("src") || "");
  let stopped = false;
  let rafId = 0;
  let lastDraw = 0;
  let painted = false;
  const events = ["loadeddata", "canplay", "playing", "seeked", "play"];

  const syncWideMode = () => {
    const wide = (video.videoWidth > 0 && video.videoHeight > 0)
      ? (video.videoWidth / video.videoHeight) >= 1.9
      : wideHint;
    video.classList.toggle("chobits-video--wide20", wide);
    host.classList.toggle("chobits-video-host--wide20", wide);
    return wide;
  };

  const needsCanvas = () => {
    if (!syncWideMode()) return true;
    const vwAspect = window.innerWidth / Math.max(window.innerHeight, 1);
    return vwAspect > (20 / 9 + 0.01);
  };

  const hideCanvas = () => {
    if (painted) {
      painted = false;
      canvas.classList.remove("is-ready");
    }
  };

  const draw = () => {
    if (stopped || !ctx || !video.isConnected || !canvas.isConnected) return false;
    if (!needsCanvas()) {
      hideCanvas();
      return false;
    }
    if (video.readyState < 2 || video.videoWidth <= 0 || video.videoHeight <= 0) return false;
    try {
      ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
      if (!painted) {
        painted = true;
        canvas.classList.add("is-ready");
      }
      return true;
    } catch {
      return false;
    }
  };

  const tick = (now) => {
    rafId = 0;
    if (stopped || !video.isConnected || !canvas.isConnected) return;
    if (!needsCanvas()) {
      hideCanvas();
      return;
    }
    if (!painted || now - lastDraw >= 50) {
      if (draw()) lastDraw = now;
    }
    if ((!video.paused && !video.ended) || !painted) {
      rafId = requestAnimationFrame(tick);
    }
  };

  const schedule = () => {
    if (!stopped && !rafId && needsCanvas()) {
      rafId = requestAnimationFrame(tick);
    }
  };

  const onFrameEvent = () => {
    draw();
    schedule();
  };

  const onViewportChange = () => {
    if (!needsCanvas()) {
      hideCanvas();
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = 0;
      }
      return;
    }
    draw();
    schedule();
  };

  syncWideMode();
  for (const ev of events) {
    video.addEventListener(ev, onFrameEvent);
  }
  video.addEventListener("loadedmetadata", onViewportChange);
  window.addEventListener("resize", onViewportChange);
  draw();
  schedule();

  return () => {
    if (stopped) return;
    stopped = true;
    if (rafId) {
      cancelAnimationFrame(rafId);
      rafId = 0;
    }
    for (const ev of events) {
      video.removeEventListener(ev, onFrameEvent);
    }
    video.removeEventListener("loadedmetadata", onViewportChange);
    window.removeEventListener("resize", onViewportChange);
    video.classList.remove("chobits-video--wide20");
    host.classList.remove("chobits-video-host--wide20");
    if (canvas.isConnected) canvas.remove();
  };
}

function startChobitsVideo(video, container, finish) {
  const showStartButton = () => {
    if (!video.isConnected || container.querySelector(".chobits-video-start")) return;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "chobits-video-start";
    button.textContent = "播放影片";
    button.addEventListener("click", event => {
      event.stopPropagation();
      video.muted = false;
      video.play().then(() => button.remove()).catch(err => {
        if (err.name !== "NotAllowedError") finish();
      });
    });
    container.firstElementChild?.append(button);
  };

  video.play().catch(error => {
    if (!video.isConnected) return;
    if (error.name !== "NotAllowedError") {
      finish();
      return;
    }
    video.muted = true;
    video.play().then(() => {
      if (!video.isConnected || container.querySelector(".chobits-video-unmute")) return;
      const unmute = document.createElement("button");
      unmute.type = "button";
      unmute.className = "chobits-video-unmute";
      unmute.textContent = "静音播放中 · 点击开启声音";
      const cleanup = () => unmute.remove();
      video.addEventListener("ended", cleanup, { once: true });
      video.addEventListener("error", cleanup, { once: true });
      unmute.addEventListener("click", event => {
        event.stopPropagation();
        video.muted = false;
        cleanup();
      });
      container.firstElementChild?.append(unmute);
    }).catch(() => showStartButton());
  });
}

function chobitsFigureAllowsLipSync(figUrl, sentenceText, showName) {
  let speaker = String(showName || "").trim();
  if (!speaker) {
    const textMatch = String(sentenceText || "").match(/^([^「\r\n:：]{1,24})「/);
    if (textMatch) {
      speaker = textMatch[1].trim();
      const body = String(sentenceText || "").slice(textMatch[0].length).replace(/」\s*$/, "").trim();
      if (!body || /^[…\.。、，！？!?\s~～—\-]+$/.test(body)) return false;
    }
  }
  if (!speaker || speaker === "本须和秀树" || speaker === "系统") return false;
  const match = String(figUrl || "").match(/chr(\d+)(?:_(?:mouth_(?:open|half)|eye_(?:close|half)))?\.png(?:$|[?#])/i);
  if (!match) return false;
  const id = Number(match[1]);
  if (!Number.isFinite(id) || id >= 268) return false;
  if (speaker === "？？？") return true;
  if (id <= 82) return speaker === "唧" || speaker === "芙蕾雅";
  if ((id >= 83 && id <= 85) || id === 112) return speaker === "店员";
  if (id >= 86 && id <= 89) return speaker === "偷窥男";
  if ((id >= 90 && id <= 91) || (id >= 199 && id <= 208)) return speaker === "植田";
  if (id >= 92 && id <= 99) return speaker === "狄塔";
  if ((id >= 100 && id <= 104) || (id >= 251 && id <= 252)) return speaker === "琴子";
  if (id >= 105 && id <= 111) return speaker === "齐玛";
  if (id >= 115 && id <= 130) return speaker === "日比谷千岁";
  if ((id >= 131 && id <= 147) || (id >= 237 && id <= 250) || (id >= 264 && id <= 267)) {
    return speaker === "国分寺稔" || speaker === "柚姬";
  }
  if (id >= 148 && id <= 151) return speaker === "大村";
  if ((id >= 152 && id <= 159) || (id >= 253 && id <= 255)) return speaker === "丝茉茉";
  if (id >= 160 && id <= 175) return speaker === "新保弘";
  if ((id >= 176 && id <= 198) || id === 257) return speaker === "清水老师";
  if (id >= 209 && id <= 211) return speaker === "小岛";
  if ((id >= 212 && id <= 236) || (id >= 261 && id <= 263)) return speaker === "大村裕美";
  return false;
}

window.inspectWebGAL = () => {
  const { currentScene, currentSentenceId, sceneStack } = R.sceneManager.sceneData;
  const st = K.getCalculationStageState();
  return {
    scene: currentScene.sceneName,
    sceneUrl: currentScene.sceneUrl,
    sentence: currentSentenceId,
    sceneStack: sceneStack.map(({ sceneName, continueLine }) => ({ sceneName, continueLine })),
    state: st,
    user: ke.getState(),
    renderedFigure: !!R.gameplay.pixiStage?.getStageObjByKey("fig-center"),
    figureTextureUrl: R.gameplay.pixiStage?.getStageObjByKey("fig-center")?.textureUrl ?? null,
    allowsLipSync: chobitsFigureAllowsLipSync(st.figName, st.showText, st.showName),
  };
};
window.inspectWebGALBacklog = () => R.backlogManager.getBacklog();
