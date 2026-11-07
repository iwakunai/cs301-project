import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';

for (const width of [1440, 390]) {
  test(`candidate confidence and mapping findings are separate at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/tests/fixtures/document-review.html?candidate-safety');
    const candidates = page.locator('.review-candidate');
    await expect(candidates).toHaveCount(7);
    const matching = candidates.nth(0);
    await expect(matching.getByText('Caleb Tan', { exact: true })).toHaveCount(2);
    await expect(matching.getByText('95% OCR confidence', { exact: true })).toBeVisible();
    await expect(matching.getByText('Conflicting values', { exact: true })).toBeVisible();
    await expect(matching.getByText('Low OCR confidence', { exact: true })).toHaveCount(0);
    await expect(matching.getByText('Profile mismatch', { exact: true })).toHaveCount(0);
    await expect(candidates.nth(1).getByText('Profile mismatch', { exact: true })).toBeVisible();
    await expect(candidates.nth(2).getByText('Repeated field', { exact: true })).toBeVisible();
    await expect(candidates.nth(2).getByText('Low OCR confidence', { exact: true })).toHaveCount(0);
    await expect(candidates.nth(3).getByText('74% OCR confidence', { exact: true })).toBeVisible();
    await expect(candidates.nth(3).getByText('Low OCR confidence', { exact: true })).toBeVisible();
    await expect(candidates.nth(4).getByText('Check field mapping', { exact: true })).toBeVisible();
    await expect(candidates.nth(5).getByText('95% recorded confidence', { exact: true })).toBeVisible();
    await expect(candidates.nth(5).getByText('Review required', { exact: true })).toBeVisible();
    await expect(candidates.nth(5).getByText('Low OCR confidence', { exact: true })).toHaveCount(0);
    await expect(candidates.nth(6).getByText(/Unrecognized or ambiguous date/)).toBeVisible();
    await expect(candidates.nth(6).getByText('Low OCR confidence', { exact: true })).toHaveCount(0);
    await expect(matching.getByRole('combobox')).toHaveValue('');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    mkdirSync('output/playwright/onboarding-candidate-safety', { recursive: true });
    await matching.screenshot({ path: `output/playwright/onboarding-candidate-safety/matching-${width}.png` });
  });
}
