/* global window, document, navigator, setTimeout */
const root = document.documentElement;
const $ = (selector, scope = document) => scope.querySelector(selector);
const $$ = (selector, scope = document) => [...scope.querySelectorAll(selector)];

const theme = $(".theme");
const showTheme = () => theme.setAttribute("aria-pressed", String(root.dataset.theme === "dark"));
theme.hidden = false;
showTheme();
theme.addEventListener("click", () => {
  root.dataset.theme = root.dataset.theme === "dark" ? "light" : "dark";
  try { window.localStorage.setItem("prescripta-site:theme", root.dataset.theme); } catch { /* sem armazenamento */ }
  showTheme();
});

// Sem JavaScript, as três respostas aparecem uma após a outra.
const check = $(".check");
check.classList.add("live");
const band = $(".band");
const show = (id) => {
  for (const answer of $$(".answer")) answer.hidden = answer.id !== `answer-${id}`;
  const state = $(`#answer-${id}`).dataset.state;
  if (state !== check.dataset.state) {
    band.classList.remove("wipe");
    void band.offsetWidth;
    band.classList.add("wipe");
  }
  check.dataset.state = state;
};
$("fieldset", check).hidden = false;
$$(".pick input").forEach((input) => input.addEventListener("change", () => show(input.value)));
show(($(".pick input:checked") ?? $(".pick input")).value);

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
