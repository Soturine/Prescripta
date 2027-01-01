import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { join } from "node:path";

import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig, type Connect, type Plugin } from "vite";

// Em produção, quem faz isto é o nginx.conf.
const portalManifest: Connect.NextHandleFunction = (request, _response, next) => {
  request.url = request.url?.replace(/^\/portal\/[^/]+\/app\.webmanifest$/, "/portal.webmanifest");
  next();
};
const sameAddressesAsNginx: Plugin = {
  name: "prescripta-portal-manifest",
  configureServer: (server) => void server.middlewares.use(portalManifest),
  configurePreviewServer: (server) => void server.middlewares.use(portalManifest),
};

const offlineVersion: Plugin = {
  name: "prescripta-offline-version",
  apply: "build",
  writeBundle({ dir }) {
    const worker = join(dir!, "sw.js");
    const source = readFileSync(worker, "utf8");
    const files = [...source.matchAll(/"(\/[^"]+\.\w+)"/g)].map(([, name]) => readFileSync(join(dir!, name)));
    const sum = files.reduce((hash, file) => hash.update(file), createHash("sha256")).digest("hex").slice(0, 8);
    writeFileSync(worker, source.replace("prescripta-offline-dev", `prescripta-offline-${sum}`));
  },
};

export default defineConfig({
  plugins: [tailwindcss(), react(), sameAddressesAsNginx, offlineVersion],
  server: {
    port: 5173,
  },
});
