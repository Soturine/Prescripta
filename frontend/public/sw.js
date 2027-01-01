/* global self, caches, fetch, Request, URL */
// Só existe para haver uma página que explica a falta de conexão. Telas, respostas da API e dados de
// pacientes nunca são guardados: o que não veio do servidor agora não aparece.
// O build troca "dev" pela soma destes arquivos: se um deles muda, os aplicativos instalados percebem.
const CACHE = "prescripta-offline-dev";
const FILES = ["/offline.html", "/offline.js", "/icons/app-192.png"];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(CACHE)
      .then((cache) => cache.addAll(FILES.map((file) => new Request(file, { cache: "reload" }))))
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((names) => Promise.all(names.filter((name) => name !== CACHE).map((name) => caches.delete(name))))
      .then(() => self.registration.navigationPreload?.enable()),
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const file = request.mode === "navigate" ? "/offline.html" : new URL(request.url).pathname;
  if (!FILES.includes(file) || request.method !== "GET" || new URL(request.url).origin !== self.location.origin) return;
  event.respondWith(
    Promise.resolve(event.preloadResponse)
      .then((early) => early ?? fetch(request))
      .catch(async (error) => {
        const kept = await caches.match(file);
        if (!kept) throw error;
        return kept;
      }),
  );
});
