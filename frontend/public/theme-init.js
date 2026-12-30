/* global window, document */
// Aplicado antes do primeiro paint; arquivo separado porque a CSP não permite script inline.
(function () {
  var preference = null;
  try { preference = window.localStorage.getItem("prescripta:theme"); } catch { /* sem armazenamento */ }
  var dark = preference === "dark" || (preference !== "light" && window.matchMedia("(prefers-color-scheme: dark)").matches);
  document.documentElement.dataset.theme = dark ? "dark" : "light";
})();
