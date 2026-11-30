import { defineConfig, devices } from '@playwright/test'

// Runs against the running stack (bash scripts/tasks.sh stack-up): the UI on :8180, the API
// behind it, Ollama on the host. Credentials come from the environment (.env), never the code.
export default defineConfig({
  testDir: './e2e',
  timeout: 300_000,
  expect: { timeout: 240_000 },
  retries: 0,
  workers: 1,
  reporter: [['list']],
  use: {
    baseURL: process.env.GROUNDCHECK_E2E_URL ?? 'http://127.0.0.1:8180',
    trace: 'retain-on-failure',
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
})
