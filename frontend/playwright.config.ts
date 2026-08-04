import { defineConfig, devices } from "@playwright/test";

// This config only manages the Next.js dev server via `webServer` below —
// the backend + Ollama + Chroma stack (FastAPI on :8000) has to already be
// running (`./dev.sh` from the repo root) since Playwright has no way to
// launch that stack itself. Chat/streaming specs hit a real local LLM and
// can take 30-90s per response; their per-test timeout is set accordingly.
export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  timeout: 45_000,
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], channel: "chrome" },
    },
  ],
  webServer: {
    command: "npm run dev",
    url: "http://localhost:3000",
    reuseExistingServer: true,
    timeout: 60_000,
  },
});
