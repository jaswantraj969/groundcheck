import { defineConfig, devices } from '@playwright/test'

// Portfolio screenshots from the demo workspace only (P11). Run against the running stack:
//   (set -a; . ../.env; set +a; npx playwright test --config playwright.screenshots.config.ts)
export default defineConfig({
  testDir: './screenshots',
  timeout: 300_000,
  expect: { timeout: 240_000 },
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.GROUNDCHECK_E2E_URL ?? 'http://127.0.0.1:8180',
    viewport: { width: 1280, height: 860 },
    deviceScaleFactor: 1,
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'], viewport: { width: 1280, height: 860 } } }],
})
