import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';

test.beforeEach(async ({ page }) => {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { id: 'fixture-admin', name: 'Synthetic Admin', email: 'admin@example.test', role: 'ADMIN', status: 'ACTIVE' },
    expiresAt: Date.now() + 60_000, capabilities: { demoTools: false }, environment: { syntheticDataOnly: true },
  }}));
  await page.route('**/api/v1/**', route => {
    if (route.request().url().endsWith('/auth/session')) return route.fallback();
    return route.abort();
  });
});

test('workspace stays readable without the demo banner and staff cards omit implementation IDs', async ({ page }) => {
  mkdirSync('output/playwright/staff-copy', { recursive: true });
  for (const width of [390, 1440]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/tests/fixtures/staff-copy.html');
    await expect(page.getByText('Demo environment · Use synthetic data only', {exact:true})).toHaveCount(0);
    await expect(page.getByRole('note')).toHaveCount(0);
    await expect(page.getByRole('heading', { name: 'Staff directory' })).toBeVisible();
    await expect(page.getByText('Staff reference', { exact: true })).toHaveCount(0);
    await expect(page.getByText(/Cognito provisioning|local prototype staff|local test inbox/)).toHaveCount(0);
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.screenshot({ path: `output/playwright/staff-copy/staff-${width}.png`, fullPage: true });
  }
});

test('evidence review shows source context without provider hash or version disclosure', async ({ page }) => {
  await page.goto('/tests/fixtures/staff-copy.html?evidence');
  await expect(page.getByRole('heading', { name: '3. Review extracted candidates' })).toBeVisible();
  await expect(page.getByText('Candidate provenance', { exact: true })).toHaveCount(0);
  await expect(page.getByText(/Original SHA-256|Your decision uses review version/)).toHaveCount(0);
  await expect(page.getByText('Document extraction', { exact: true })).toHaveCount(2);
  await expect(page.getByText('Document extraction', { exact: true }).first()).toBeVisible();
  await page.screenshot({ path: 'output/playwright/staff-copy/evidence.png', fullPage: true });
});

test('audio capture states the distinct recording and upload limits', async ({ page }) => {
  await page.goto('/tests/fixtures/staff-copy.html?record');
  await expect(page.getByText('Record up to 5 minutes or upload audio up to 10 minutes. Listen before uploading, then review the transcript and summary.')).toBeVisible();
  await expect(page.getByText(/Use fictional conversations only/)).toHaveCount(0);
  await page.screenshot({ path: 'output/playwright/staff-copy/record.png', fullPage: true });
});
