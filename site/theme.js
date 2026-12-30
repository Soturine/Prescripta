/* global window, document */
// Antes do primeiro desenho da página; a CSP não permite script embutido.
(function () {
  var choice = null;
  try { choice = window.localStorage.getItem("prescripta-site:theme"); } catch { /* sem armazenamento */ }
  var dark = choice ? choice === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
  document.documentElement.dataset.theme = dark ? "dark" : "light";
})();
