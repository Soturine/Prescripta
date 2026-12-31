import { defineConfig, devices } from "@playwright/test";

/** Testa a pasta `_demo/` já montada por `scripts/build_demo.mjs`, no mesmo caminho do GitHub Pages. */
export default defineConfig({
  testDir: "./demo/e2e",
  timeout: 90_000,
  expect: { timeout: 15_000 },
  fullyParallel: true,
  workers: 3,
  reporter: "line",
  outputDir: "test-results/demo",
  use: { baseURL: "http://127.0.0.1:5178/Prescripta/demo/", locale: "pt-BR", trace: "retain-on-failure" },
  projects: [
    { name: "chromium", use: { ...devices["Desktop Chrome"] } },
    { name: "firefox", use: { ...devices["Desktop Firefox"] } },
    { name: "webkit-celular", use: { ...devices["iPhone 15"] } },
  ],
  webServer: {
    command: "npm run preview -- --config vite.demo.config.ts --host 127.0.0.1 --port 5178 --strictPort --bypass-lock",
    url: "http://127.0.0.1:5178/Prescripta/demo/",
    reuseExistingServer: false,
  },
});
