const dialog = document.createElement('dialog');
dialog.className = 'scene-inspector';
dialog.setAttribute('aria-labelledby', 'scene-inspector-title');
dialog.innerHTML = `
  <header>
    <h2 id="scene-inspector-title">查看画面</h2>
    <button type="button" data-zoom="out" aria-label="缩小">−</button>
    <button type="button" data-zoom="in" aria-label="放大">＋</button>
    <button type="button" data-save aria-label="保存截图">截图</button>
    <button type="button" data-close autofocus>关闭</button>
  </header>
  <div class="scene-inspector__viewport">
    <canvas role="img" aria-label="当前剧情画面"></canvas>
  </div>
`;
document.body.append(dialog);

const viewport = dialog.querySelector('.scene-inspector__viewport');
const picture = viewport.querySelector('canvas');
const zoomIn = dialog.querySelector('[data-zoom="in"]');
const zoomOut = dialog.querySelector('[data-zoom="out"]');
const saveBtn = dialog.querySelector('[data-save]');
const openButton = document.createElement('button');
openButton.type = 'button';
openButton.className = 'scene-inspector-toggle';
openButton.textContent = '查看画面';
openButton.hidden = true;
openButton.setAttribute('aria-haspopup', 'dialog');
document.body.append(openButton);

const maxZoom = 4;
let zoom = 1;
let x = 0;
let y = 0;
let drag;

function placePicture() {
  const { clientWidth: width, clientHeight: height } = viewport;
  const fit = Math.min(width / picture.width, height / picture.height);
  const fittedWidth = picture.width * fit;
  const fittedHeight = picture.height * fit;
  const maxX = Math.max(0, (fittedWidth * zoom - width) / 2);
  const maxY = Math.max(0, (fittedHeight * zoom - height) / 2);
  x = Math.min(maxX, Math.max(-maxX, x));
  y = Math.min(maxY, Math.max(-maxY, y));
  picture.style.width = `${fittedWidth}px`;
  picture.style.height = `${fittedHeight}px`;
  picture.style.transform = `translate(-50%, -50%) translate(${x}px, ${y}px) scale(${zoom})`;
  viewport.classList.toggle('can-pan', maxX > 0 || maxY > 0);
  zoomIn.disabled = zoom >= maxZoom;
  zoomOut.disabled = zoom <= 1;
}

function changeZoom(factor, clientX, clientY) {
  const bounds = viewport.getBoundingClientRect();
  const focusX = clientX === undefined ? 0 : clientX - bounds.left - bounds.width / 2;
  const focusY = clientY === undefined ? 0 : clientY - bounds.top - bounds.height / 2;
  const nextZoom = Math.min(maxZoom, Math.max(1, zoom * factor));
  const ratio = nextZoom / zoom;
  x = focusX - (focusX - x) * ratio;
  y = focusY - (focusY - y) * ratio;
  zoom = nextZoom;
  placePicture();
}

function openInspector() {
  const source = document.getElementById('pixiCanvas');
  if (!source?.width || !source.height || dialog.open) return false;

  document.dispatchEvent(new Event('webgal:inspect-picture'));
  picture.width = source.width;
  picture.height = source.height;
  picture.getContext('2d').drawImage(source, 0, 0);
  zoom = 1;
  x = 0;
  y = 0;
  dialog.showModal();
  placePicture();
  return true;
}

openButton.addEventListener('click', openInspector);
window.openChobitsSceneInspector = openInspector;
saveBtn.addEventListener('click', () => {
  if (!picture.width || !picture.height) return;
  const link = document.createElement('a');
  link.download = `chobits-scene-${Date.now()}.png`;
  link.href = picture.toDataURL('image/png');
  link.click();
});
dialog.querySelector('[data-close]').addEventListener('click', () => dialog.close());
dialog.addEventListener('close', () => {
  drag = undefined;
  picture.width = 1;
  picture.height = 1;
});
dialog.addEventListener('keydown', event => event.stopPropagation());
dialog.addEventListener('wheel', event => event.stopPropagation(), { passive: true });
zoomIn.addEventListener('click', () => changeZoom(1.5));
zoomOut.addEventListener('click', () => changeZoom(1 / 1.5));
viewport.addEventListener('wheel', event => {
  event.preventDefault();
  if (event.deltaY) changeZoom(event.deltaY < 0 ? 1.15 : 1 / 1.15, event.clientX, event.clientY);
}, { passive: false });

viewport.addEventListener('pointerdown', event => {
  if (drag || !event.isPrimary || event.button !== 0 || !viewport.classList.contains('can-pan')) return;
  viewport.setPointerCapture(event.pointerId);
  drag = { id: event.pointerId, left: event.clientX - x, top: event.clientY - y };
});
viewport.addEventListener('pointermove', event => {
  if (drag?.id !== event.pointerId) return;
  x = event.clientX - drag.left;
  y = event.clientY - drag.top;
  placePicture();
});
viewport.addEventListener('lostpointercapture', event => {
  if (drag?.id === event.pointerId) drag = undefined;
});

viewport.addEventListener('touchstart', event => {
  if (drag || !viewport.classList.contains('can-pan') || event.touches.length !== 1) return;
  const touch = event.touches[0];
  drag = { id: touch.identifier, left: touch.clientX - x, top: touch.clientY - y, isTouch: true };
}, { passive: true });
viewport.addEventListener('touchmove', event => {
  if (!drag?.isTouch) return;
  const touch = [...event.changedTouches].find(t => t.identifier === drag.id);
  if (!touch) return;
  x = touch.clientX - drag.left;
  y = touch.clientY - drag.top;
  placePicture();
}, { passive: true });
viewport.addEventListener('touchend', event => {
  if (!drag?.isTouch) return;
  drag = undefined;
  placePicture();
});
viewport.addEventListener('touchcancel', () => {
  if (!drag?.isTouch) return;
  drag = undefined;
  placePicture();
});

new ResizeObserver(() => {
  if (dialog.open) placePicture();
}).observe(viewport);

function updateButton() {
  // 严格对齐原版 PS2：原版在常规对白、房间互动中绝无右上角通用“查看画面”浮窗。
  // 仅在明确启用（如剧情鉴赏模式或显式调试指令）时按需激活，杜绝破坏原作沉浸感。
  const isEnabled = document.getElementById('FullScreenClick')?.dataset.inspectPicture === 'true';
  const forceEnable = window.FORCE_SCENE_INSPECTOR === true;
  openButton.hidden = !(isEnabled && forceEnable);
}

const root = document.getElementById('root');
if (root) {
  new MutationObserver(updateButton).observe(root, {
    attributeFilter: ['data-inspect-picture'],
    childList: true,
    subtree: true,
  });
  updateButton();
}
