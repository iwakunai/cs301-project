import { defineConfig } from '@playwright/test';

export default defineConfig({
  webServer: process.env.START_KYC_CONTACT_SERVER === '1' ? {
    command: 'npm run dev -- --host 127.0.0.1 --port 3107 --strictPort',
    url: 'http://127.0.0.1:3107/tests/fixtures/kyc-contacts.html',
    reuseExistingServer: false,
    timeout: 30_000,
  } : process.env.START_CLOUD_SIGNIN_SERVER === '1' ? {
    command: 'npm run dev -- --host 127.0.0.1 --port 3106 --strictPort',
    url: 'http://127.0.0.1:3106/tests/fixtures/cloud-signin.html',
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
    env: { VITE_AUTH_MODE: 'cognito', VITE_COGNITO_SIGN_IN_UI: 'custom', VITE_COGNITO_CLIENT_ID: 'syntheticclient',
      VITE_COGNITO_USER_POOL_ID: 'ap-southeast-1_SYNTHETIC', VITE_COGNITO_DOMAIN: 'https://synthetic.auth.ap-southeast-1.amazoncognito.com',
      CLOUD_DEV_ORIGIN: 'https://synthetic.invalid' },
  } : process.env.START_FEEDBACK_SERVER === '1' ? {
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
