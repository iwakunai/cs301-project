import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';

for (const width of [1440, 390]) for (const terse of [false, true]) {
  test(`AI task fields prefill, remain editable and require confirmation at ${width}px, terse=${terse}`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto('/tests/fixtures/dated-followups.html?no-file&ai-task-draft' + (terse ? '&terse-meeting' : ''));
    const toggle = page.getByRole('navigation', { name: 'Review panes' }).getByRole('button', { name: /^Tasks/ });
    if (await toggle.isVisible()) await toggle.click();
    const title = terse ? 'Prepare for the next client meeting' : 'Arrange meeting about address and income proof';
    const description = terse ? 'Prepare for and attend the next meeting noted in the source.' : 'Follow up on the requested client meeting and the planned address and income documents. Confirm the arrangement with the client.';
    const quote = terse ? 'Next meeting on 10 November' : 'client wants to meetup at 17 December , will bring address proof and proof of income as well';
    const due = terse ? '2026-11-10' : '2026-12-17';
    const suggestion = page.getByRole('article', { name: 'Suggested task 1', exact: true });
    await expect(suggestion.locator('.review-task-expand')).toHaveText(title);
    if (await suggestion.locator('.review-task-expand').getAttribute('aria-expanded') !== 'true') await suggestion.locator('.review-task-expand').click();
    await suggestion.getByRole('button', { name: 'Add task', exact: true }).click();
    await expect(page.getByLabel('Task title', { exact: true })).toHaveValue(title);
    await expect(page.getByLabel('Task description', { exact: true })).toHaveValue(description);
    await expect(page.getByLabel('Task due date', { exact: true })).toHaveValue(due);
    await expect(page.getByRole('button', { name: 'Add to draft', exact: true })).toBeDisabled();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    mkdirSync('output/playwright/ai-task-drafts', { recursive: true });
    await page.screenshot({ path: `output/playwright/ai-task-drafts/${width}-${terse}.png`, fullPage: true });
    await page.getByLabel('Task due date', { exact: true }).scrollIntoViewIfNeeded();
    await expect(page.getByLabel('Task due date', { exact: true })).toBeVisible();
    await page.screenshot({ path: `output/playwright/ai-task-drafts/${width}-${terse}-date.png`, fullPage: true });
    await page.getByLabel('Task title', { exact: true }).fill('Review the meeting details');
    await page.getByRole('checkbox').check();
    await page.getByRole('button', { name: 'Add to draft', exact: true }).click();
    await page.getByRole('button', { name: 'Save draft', exact: true }).click();
    const saved = JSON.parse(await page.getByRole('status', { name: 'Fixture saved task fields' }).textContent() || '[]');
    expect(saved[0].title).toBe('Review the meeting details');
    expect(saved[0].description).toContain(description);
    expect(saved[0].description).toContain('Source excerpt: ' + quote);
    expect(saved[0].dueDate).toBe(due);
    await expect(page.getByRole('status', { name: 'Fixture decision' })).toHaveText('Decision: none; calls: 0');
  });
}
