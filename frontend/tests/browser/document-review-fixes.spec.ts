import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';

test('pending candidates and findings stay visible while source coordinates and saved decisions are collapsed', async ({ page }) => {
  await page.goto('/tests/fixtures/document-review.html');
  await expect(page.getByRole('combobox', { name: 'Disposition for State, document 1, field 1' })).toBeVisible();
  await expect(page.getByText('Resolve the State mismatch before approval.')).toBeVisible();
  await expect(page.getByText('State: Singapore', { exact: false }).first()).toBeVisible();
  const source = page.locator('.review-candidate').first();
  await expect(source.getByText('OCR source-line pixels: left 100, top 200', { exact: true })).toBeHidden();
  await source.getByText('Source location', { exact: true }).click();
  await expect(source.getByText('OCR source-line pixels: left 100, top 200', { exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Saved address', exact: true })).toBeHidden();
  await page.getByText('Reviewed candidates (1)', { exact: true }).click();
  await expect(page.getByText('Saved decision reason: Compared the exact original address.')).toBeVisible();
});

test('history shows retained originals, prior decisions and read-only candidates without changing the current review', async ({ page }) => {
  await page.goto('/tests/fixtures/document-review.html');
  await page.getByText('Previous document reviews', { exact: true }).click();
  await expect(page.getByText('Cycle 1 - APPROVED', { exact: true })).toBeVisible();
  await expect(page.getByText('Originals reviewed in the earlier cycle.')).toBeVisible();
  const old = page.getByRole('article', { name: 'Historical document: old-passport.pdf' });
  await old.getByRole('button', { name: 'View saved candidates' }).click();
  const modal = page.getByRole('dialog', { name: 'Saved document decisions' });
  await expect(modal).toContainText('Reviewed value: Singapore');
  await expect(modal).toContainText('Corrected from the original.');
  await expect(modal.locator('input,select,textarea')).toHaveCount(0);
  mkdirSync('output/playwright/document-review-fixes', { recursive: true });
  await page.screenshot({ path: 'output/playwright/document-review-fixes/saved-decisions.png', fullPage: true });
  await modal.getByRole('button', { name: 'Close dialog' }).click();
  await old.getByRole('button', { name: 'Inspect historical original' }).click();
  await expect(page.getByRole('dialog').getByRole('link', { name: 'Open original in a new tab' })).toHaveAttribute('href', '/synthetic-original');
  await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).click();
  await page.getByRole('button', { name: 'Older history' }).click();
  await expect(page.getByText('Earlier original; cycle was not recorded', { exact: false })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Older history' })).toBeDisabled();
  await expect(page.getByRole('combobox', { name: 'Disposition for State, document 1, field 1' })).toHaveValue('');
  await expect(page.getByText('1 pending', { exact: false })).toBeVisible();
});

test('waiting time and provider stage are distinct and do not invent progress or queue position', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/tests/fixtures/document-review.html');
  await expect(page.getByText(/Waiting to start/)).toBeVisible();
  await expect(page.getByText(/3m \d+s since the original was saved/)).toBeVisible();
  await expect(page.getByText('Awaiting OCR result', { exact: true })).toBeVisible();
  await expect(page.getByRole('progressbar')).toHaveCount(0);
  await expect(page.getByText('No completion time or queue position is available.', { exact: false }).first()).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  mkdirSync('output/playwright/document-review-fixes', { recursive: true });
  await page.screenshot({ path: 'output/playwright/document-review-fixes/mobile.png', fullPage: true });
});
