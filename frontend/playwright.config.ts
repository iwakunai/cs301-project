import { defineConfig } from '@playwright/test';

export default defineConfig({
  webServer: process.env.START_FEEDBACK_SERVER === '1' ? {
    command: 'npm run dev -- --host 127.0.0.1 --port 3105 --strictPort',
    url: 'http://127.0.0.1:3105/tests/fixtures/feedback.html',
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  } : undefined,
  testDir: './tests/browser',
  workers: 1,
  retries: 0,
  timeout: 240_000,
  expect: { timeout: 15_000 },
  reporter: [['list'], ['json', { outputFile: 'output/playwright/results.json' }]],
  use: { baseURL: process.env.FRONTEND_URL || 'http://localhost:3000', viewport: { width: 1440, height: 900 }, headless: true, actionTimeout: 15_000, trace: 'off', screenshot: 'only-on-failure' },
});
