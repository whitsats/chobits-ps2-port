import { chooseInteraction, observeInteraction } from './interaction-runtime.js';

const credits = document.createElement('section');
credits.id = 'ending-credits';
credits.setAttribute('aria-label', '制作人员');
credits.hidden = true;
credits.innerHTML = `
  <div class="ending-staff"><h2>制作人员</h2><div class="ending-names"></div></div>
  <button type="button">返回标题</button>`;
document.querySelector('#root').append(credits);

const names = credits.querySelector('.ending-names');
let activeMenu;
let playback;
let cards;
const cardBase = new URL('./game/background/ending/', import.meta.url);

credits.querySelector('button').addEventListener('click', event => {
  event.stopPropagation();
  chooseInteraction(activeMenu, 'ending_close');
});

async function loadCards() {
  const response = await fetch(new URL('./game/ending-staff.json', import.meta.url));
  if (!response.ok) throw new Error('Could not load ending staff');
  return response.json();
}

function showCards(timeline, menu) {
  let index = 0;
  function next() {
    if (activeMenu !== menu || index === timeline.length) return;
    const cardGroup = [timeline[index++]];
    while (index < timeline.length && timeline[index].frames === 0) {
      cardGroup.push(timeline[index++]);
    }
    const images = cardGroup.map(card => {
      const image = document.createElement('img');
      image.alt = '';
      image.src = new URL('staff' + String(card.image).padStart(2, '0') + '.png', cardBase);
      return image;
    });
    names.replaceChildren(...images);
    const delay = timeline[index]?.frames ?? 0;
    playback = setTimeout(next, Math.max(650, delay * 1000 / 60));
  }
  next();
}

observeInteraction(({ scene, menu, options }) => {
  const active = scene === 'D_credits.txt' && options.some(option => option.id === 'ending_close');
  document.documentElement.classList.toggle('ending-still', /^L_S_08_0\d\d\.txt$/.test(scene ?? ''));
  document.documentElement.classList.toggle('ending-credits-active', active);
  credits.hidden = !active;
  if (activeMenu === (active ? menu : undefined)) return;
  clearTimeout(playback);
  activeMenu = active ? menu : undefined;
  names.replaceChildren();
  if (!active) return;
  cards ??= loadCards();
  cards.then(timeline => {
    if (activeMenu === menu) showCards(timeline, menu);
  }).catch(error => console.warn(error.message));
});
