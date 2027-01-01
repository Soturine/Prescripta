/* global window, document, navigator, setTimeout, IntersectionObserver */
const root = document.documentElement;
const $ = (selector, scope = document) => scope.querySelector(selector);
const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];

const wipe = (element) => {
  element.classList.remove("wipe");
  void element.offsetWidth;
  element.classList.add("wipe");
};

const theme = $(".theme");
const showTheme = () => theme.setAttribute("aria-pressed", String(root.dataset.theme === "dark"));
theme.hidden = false;
showTheme();
theme.addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { window.localStorage.setItem("prescripta-site:theme", root.dataset.theme); } catch { /* sem armazenamento */ }
  showTheme();
});

// Sem JavaScript, o dia aparece inteiro, um horário após o outro.
const day = $(".day");
const slots = $$(".slot", day);
const openSlot = (chosen) => {
  for (const slot of slots) {
    const open = slot === chosen;
    slot.toggleAttribute("data-open", open);
    $(".body", slot).hidden = !open;
    $(".open", slot).setAttribute("aria-expanded", String(open));
  }
};
day.classList.add("live");
openSlot(slots[0]);
slots.forEach((slot, index) => {
  const button = $(".open", slot);
  button.addEventListener("click", () => {
    if (slot.hasAttribute("data-open")) return;
    openSlot(slot);
    wipe($(".shot", slot));
    // No celular o horário anterior fecha acima deste e empurraria a tela.
    if (button.getBoundingClientRect().top < 0) button.scrollIntoView({ block: "start" });
  });
  button.addEventListener("keydown", (event) => {
    const step = { ArrowDown: 1, ArrowUp: -1 }[event.key];
    if (!step) return;
    event.preventDefault();
    $(".open", slots[(index + step + slots.length) % slots.length]).focus();
  });
});

// Sem JavaScript, as três respostas aparecem uma após a outra.
const check = $(".check");
check.classList.add("live");
const band = $(".band");
const show = (id) => {
  for (const answer of $$(".answer")) answer.hidden = answer.id !== `answer-${id}`;
  const state = $(`#answer-${id}`).dataset.state;
  if (state !== check.dataset.state) wipe(band);
  check.dataset.state = state;
};
$("fieldset", check).hidden = false;
$$(".pick input").forEach((input) => input.addEventListener("change", () => show(input.value)));
show(($(".pick input:checked") ?? $(".pick input")).value);
new IntersectionObserver((entries, observer) => {
  if (!entries.some((entry) => entry.isIntersecting)) return;
  observer.disconnect();
  wipe(band);
}).observe(band);

const video = $("video");
$$(".chapters button").forEach((button) => button.addEventListener("click", () => {
  video.currentTime = Number(button.dataset.at);
  void video.play();
}));

const filter = $(".filter");
filter.hidden = false;
$$("input", filter).forEach((input) => input.addEventListener("change", () => {
  for (const item of $$(".screens li")) item.hidden = input.value !== "all" && item.dataset.group !== input.value;
}));

const dialog = $("dialog");
let opener = null;
$$(".shot").forEach((button) => button.addEventListener("click", () => {
  const image = $("img", button);
  opener = button;
  $("#zoom-t").textContent = image.alt;
  Object.assign($("img", dialog), { src: image.src, alt: image.alt });
  dialog.showModal();
}));
$("button", dialog).addEventListener("click", () => dialog.close());
dialog.addEventListener("click", (event) => { if (event.target === dialog) dialog.close(); });
dialog.addEventListener("close", () => opener?.focus());

$$(".copy").forEach((button) => {
  if (!navigator.clipboard) return;
  button.hidden = false;
  const label = button.textContent;
  button.addEventListener("click", async () => {
    await navigator.clipboard.writeText($("code", button.parentElement).textContent);
    button.textContent = button.dataset.done;
    setTimeout(() => { button.textContent = label; }, 2000);
  });
});
