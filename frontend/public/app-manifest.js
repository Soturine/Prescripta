/* global window, document */
// O portal instala a clínica em que a pessoa está. O servidor entrega o mesmo arquivo em cada clínica, e os
// endereços relativos dele apontam para ela.
(function () {
  var clinic = /^\/portal\/[^/]+(?=\/|$)/.exec(window.location.pathname);
  if (clinic) document.querySelector("link[rel=manifest]").setAttribute("href", clinic[0] + "/app.webmanifest");
})();
