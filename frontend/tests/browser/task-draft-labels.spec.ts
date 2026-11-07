import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';

const cases = [
  { mode: 'ready', notice: 'AI task drafts ready. Review before adding.', labels: ['AI drafted', 'AI drafted'] },
  { mode: 'partial', notice: 'Some AI drafts couldn’t be used. Check each suggestion.', labels: ['AI drafted', 'From source'] },
  { mode: 'fallback', notice: 'AI task drafts couldn’t be used. Review the source suggestions.', labels: ['From source', 'From source'] },
  { mode: 'empty', notice: 'No AI-written tasks available. Check the source for follow-ups.', labels: ['From source', 'From source'] },
  { mode: 'legacy', notice: '', labels: ['Suggested', 'Suggested'] },
  { mode: 'rejected-no-tasks', notice: 'AI task drafts couldn’t be used. Add a task manually.', labels: [] },
];

for (const width of [1440, 390]) for (const item of cases) {
  test(`task origin ${item.mode} is clear and read-only at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(`/tests/fixtures/dated-followups.html?no-file&summary-unavailable&task-origin=${item.mode}`);
    const toggle = page.getByRole('navigation', { name: 'Review panes' }).getByRole('button', { name: /^Tasks/ });
    if (await toggle.isVisible()) await toggle.click();
    const notice = page.getByRole('status', { name: 'Task drafting status' });
    if (item.notice) await expect(notice).toHaveText(item.notice);
    else await expect(notice).toHaveCount(0);
    const cards = page.getByRole('article', { name: /^Suggested task \d+$/ });
    await expect(cards).toHaveCount(item.labels.length);
    for (const [index, label] of item.labels.entries()) {
      await expect(cards.nth(index).locator('.review-task-meta span')).toHaveText(label);
    }
    await expect(page.getByRole('status', { name: 'Fixture decision' })).toHaveText('Decision: none; calls: 0');
    await expect(page.getByRole('status', { name: 'Fixture selected drafts' })).toHaveText('Selected drafts: none');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    if (['partial', 'fallback', 'legacy'].includes(item.mode)) {
      mkdirSync('output/playwright/task-draft-labels', { recursive: true });
      await page.screenshot({ path: `output/playwright/task-draft-labels/${item.mode}-${width}.png`, fullPage: true });
    }
  });
}
