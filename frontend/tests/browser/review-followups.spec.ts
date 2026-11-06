import { test, expect, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';

const fixture = '/tests/fixtures/review-followups.html';
async function session(page: Page) {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { id: 'fixture-session-user', name: 'Synthetic Agent', email: 'staff@example.test', role: 'AGENT', status: 'ACTIVE', version: 1 },
    expiresAt: Date.now() + 3_600_000, capabilities: { demoTools: false },
  } }));
}

test('an empty or failed dashboard never says clients are verified', async ({ page }) => {
  await session(page);
  await page.goto(fixture);
  await expect(page.getByRole('heading', { name: 'No clients to review' })).toBeVisible();
  await expect(page.getByText('These clients are verified')).toHaveCount(0);
  mkdirSync('output/playwright/review-followups', { recursive: true });
  await page.screenshot({ path: 'output/playwright/review-followups/dashboard-empty.png', fullPage: true });
  await page.goto(`${fixture}?clients-error`);
  await expect(page.getByRole('heading', { name: 'Review signals unavailable' })).toBeVisible();
  await expect(page.getByText('These clients are verified')).toHaveCount(0);
});

test('a missing decision note is reported beside the buttons and moves focus to the field', async ({ page }) => {
  await session(page);
  await page.goto(`${fixture}?evidence`);
  const notes = page.getByLabel('Decision notes', { exact: true });
  await expect(page.getByText('Decision notes (required)')).toBeVisible();
  await page.getByRole('button', { name: 'Reject onboarding', exact: true }).click();
  const error = page.locator('#evidence-decision-error');
  await expect(error).toContainText('Record decision notes of at least five characters');
  await expect(notes).toBeFocused();
  await expect(notes).toHaveAttribute('aria-invalid', 'true');
  await expect(page.getByLabel('Fixture decisions')).toHaveText('');
  mkdirSync('output/playwright/review-followups', { recursive: true });
  await page.locator('.review-final-decision').screenshot({ path: 'output/playwright/review-followups/decision-error.png' });
  await notes.fill('Inspected the originals.');
  await expect(error).toHaveCount(0);
  await page.getByRole('button', { name: 'Reject onboarding', exact: true }).click();
  await expect(page.getByLabel('Fixture decisions')).toHaveText('REJECTED:Inspected the originals.');
});

test('the draft warning names a section switch only within one client', async ({ page }) => {
  await session(page);
  await page.goto(fixture);
  const message = (from: string, to: string) => page.evaluate(async ([a, b]) => {
    const guard = await import('/src/components/draftGuard.ts' as string);
    return guard.hashChangeMessage(a, b) ?? null;
  }, [from, to]);
  expect(await message('#client/abc/overview', '#client/abc/evidence')).toContain('another section of this client');
  expect(await message('#client/abc/overview', '#client/xyz/overview')).toBeNull();
  expect(await message('#client/abc/overview', '#clients')).toBeNull();
  expect(await message('#clients', '#staff')).toBeNull();
});

test('timestamps show the Singapore day and defaults count from it', async ({ page }) => {
  await session(page);
  await page.goto(fixture);
  const dates = await page.evaluate(async () => {
    const dates = await import('/src/components/singaporeDate.ts' as string);
    return { late: dates.singaporeDay('2026-11-05T16:30:00Z'), early: dates.singaporeDay('2026-11-05T15:30:00Z'), today: dates.singaporeDay(), week: dates.singaporeDayPlus(7) };
  });
  expect(dates.late).toBe('2026-11-06');
  expect(dates.early).toBe('2026-11-05');
  const gap = (Date.parse(dates.week) - Date.parse(dates.today)) / 86_400_000;
  expect(gap).toBe(7);
});
