/* global window, document, navigator */
(function () {
  var texts = {
    en: ["No connection", "Prescripta keeps no patient data on this device, so it needs the network to open.", "Try again"],
    es: ["Sin conexión", "Prescripta no guarda datos de pacientes en este dispositivo, por eso necesita la red para abrirse.", "Intentar de nuevo"],
  };
  var chosen = null;
  try { chosen = window.localStorage.getItem("prescripta:locale"); } catch { /* sem armazenamento */ }
  var language = (chosen || navigator.language || "").slice(0, 2);
  var button = document.querySelector("button");
  if (texts[language]) {
    document.documentElement.lang = language;
    document.title = texts[language][0] + " | Prescripta";
    document.querySelector("h1").textContent = texts[language][0];
    document.querySelector("p").textContent = texts[language][1];
    button.textContent = texts[language][2];
  }
  button.addEventListener("click", function () { window.location.reload(); });
  window.addEventListener("online", function () { window.location.reload(); });
})();
