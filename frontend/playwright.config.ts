import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests/browser',
  workers: 1,
  retries: 0,
  timeout: 240_000,
  expect: { timeout: 15_000 },
  reporter: [['list'], ['json', { outputFile: 'output/playwright/results.json' }]],
  use: { baseURL: process.env.FRONTEND_URL || 'http://localhost:3000', viewport: { width: 1440, height: 900 }, headless: true, actionTimeout: 15_000, trace: 'off', screenshot: 'only-on-failure' },
});
