// The walkthrough switches between bundled examples. No vault, login or network is needed.
'use strict';

const select = (selector) => document.querySelector(selector);
const all = (selector) => Array.from(document.querySelectorAll(selector));
const menu = select('#menu');
const sections = select('#sections');
const locale = select('#locale');
function toggleMenu(open) {
  menu.setAttribute('aria-expanded', String(open));
  sections.classList.toggle('open', open);
}
menu.hidden = false;
menu.addEventListener('click', () => toggleMenu(!sections.classList.contains('open')));
document.addEventListener('keydown', (event) => {
  if (event.key === 'Escape' && sections.classList.contains('open')) {
    toggleMenu(false);
    menu.focus();
  }
});
document.addEventListener('click', (event) => {
  if (!menu.contains(event.target)) toggleMenu(false);
});
function setLocaleLink() {
  const fragment = location.hash;
  locale.hash = ['#demo', '#start', '#results', '#faq'].includes(fragment) ? fragment : '';
}
setLocaleLink();
window.addEventListener('hashchange', setLocaleLink);

function switchTo(buttons, index) {
  buttons.forEach((button, n) => {
    button.disabled = false;
    button.setAttribute('aria-pressed', String(n === index));
    document.getElementById(button.getAttribute('aria-controls')).hidden = n !== index;
  });
}

const scenes = all('.tour button');
scenes.forEach((button, n) => button.addEventListener('click', () => switchTo(scenes, n)));
switchTo(scenes, 0);
select('.tour').hidden = false;

const methods = all('.methods button');
methods.forEach((method, n) => method.addEventListener('click', () => switchTo(methods, n)));
switchTo(methods, 0);
select('.methods').hidden = false;

const dates = all('.dates button');
dates.forEach((date, n) => date.addEventListener('click', () => switchTo(dates, n)));
switchTo(dates, 2);

const story = select('.story');
const play = select('#play');
const steps = all('.step');
let current = 0;
let timer;
function showStep(index, running) {
  clearTimeout(timer);
  current = index;
  switchTo(steps, current);
  story.classList.toggle('playing', running);
  const state = running ? 'pause' : current === steps.length - 1 ? 'replay' : 'play';
  play.dataset.state = state;
  play.querySelector('span').textContent = play.dataset[state];
  if (running) {
    timer = setTimeout(() => {
      if (current + 1 < steps.length) showStep(current + 1, true);
      else showStep(current, false);
    }, 6000);
  }
}
play.hidden = false;
steps.forEach((step, n) => step.addEventListener('click', () => showStep(n, false)));
play.addEventListener('click', () => {
  if (play.dataset.state === 'pause') showStep(current, false);
  else showStep(play.dataset.state === 'replay' ? 0 : current, true);
});
function pauseDemo() {
  if (story.classList.contains('playing')) showStep(current, false);
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) pauseDemo();
});
window.addEventListener('hashchange', () => {
  if (location.hash !== '#demo') pauseDemo();
});
showStep(0, false);

const toast = select('.toast');
let dismiss;
all('.copy').forEach((button) => {
  button.hidden = false;
  button.addEventListener('click', async () => {
    const code = button.previousElementSibling;
    clearTimeout(dismiss);
    all('.copied').forEach((item) => item.classList.remove('copied'));
    try {
      await navigator.clipboard.writeText(code.textContent);
      button.classList.add('copied');
      toast.textContent = toast.dataset.copied;
    } catch {
      const range = document.createRange();
      range.selectNodeContents(code);
      const selection = window.getSelection();
      selection.removeAllRanges();
      selection.addRange(range);
      toast.textContent = toast.dataset.select;
    }
    dismiss = setTimeout(() => {
      button.classList.remove('copied');
      toast.textContent = '';
    }, 2400);
  });
});
document.documentElement.classList.add('enhanced');
