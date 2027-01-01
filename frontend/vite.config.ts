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

export default defineConfig({
  plugins: [tailwindcss(), react(), sameAddressesAsNginx],
  server: {
    port: 5173,
  },
});
