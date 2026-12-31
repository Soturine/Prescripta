import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Demonstração estática. O build normal da aplicação não usa este arquivo.
export default defineConfig({
  root: "demo",
  base: "/Prescripta/demo/",
  publicDir: "../public",
  plugins: [tailwindcss(), react()],
  worker: { format: "es" },
  build: { outDir: "../../_demo", emptyOutDir: true, license: { fileName: "licenses/interface.md" } },
});
