import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdirSync } from 'node:fs';

async function open(page: Page, query = '', role = 'AGENT') {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { id: 'fixture-session-user', name: 'Synthetic Agent', email: 'staff@example.test', role, status: 'ACTIVE', version: 1 },
    expiresAt: Date.now() + 3_600_000, capabilities: { demoTools: false },
  } }));
  await page.goto(`/tests/fixtures/client-cleanup.html${query}`);
  await expect(page.getByText('Lim, Daniel', { exact: true }).first()).toBeVisible();
}

test('profile omits developer metadata and destructive action remains keyboard accessible', async ({ page }) => {
  await open(page);
  mkdirSync('output/playwright/client-cleanup', { recursive: true });
  await expect(page.getByText('Client ID', { exact: true })).toBeVisible();
  await page.screenshot({ path: 'output/playwright/client-cleanup/profile-desktop.png', fullPage: true });
  await expect(page.getByText(/System Generated|Authoritative Version|Client record lifecycle|About this section|v27/)).toHaveCount(0);
  const actions = page.locator('summary').filter({ hasText: 'Client actions' });
  await actions.focus();
  await page.keyboard.press('Enter');
  const remove = page.getByRole('button', { name: 'Delete client', exact: true });
  await remove.focus();
  await page.keyboard.press('Enter');
  const dialog = page.getByRole('dialog', { name: 'Delete client?' });
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText('Their record and history will be retained');
  await expect(dialog).toContainText('Account closure requires a current zero balance and no pending transactions.');
  await expect(dialog.getByRole('button', { name: 'Delete client', exact: true })).toBeDisabled();
  await page.screenshot({ path: 'output/playwright/client-cleanup/delete-confirmation.png', fullPage: true });
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  await expect(remove).toBeFocused();
  await page.keyboard.press('Escape');
  await expect(actions).toBeFocused();
  await expect(remove).toBeHidden();
  const results = await new AxeBuilder({ page }).analyze();
  expect(results.violations).toEqual([]);
});

test('deletion sends existing client/version and preserves reason on failure', async ({ page }) => {
  await open(page, '?delete-error&accounts-closed');
  await page.locator('summary').filter({ hasText: 'Client actions' }).click();
  await page.getByRole('button', { name: 'Delete client', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Reason for deletion').fill('Client requested closure');
  await dialog.getByRole('button', { name: 'Delete client', exact: true }).click();
  await expect(dialog).toContainText('Close all client accounts before deleting this client.');
  await expect(dialog.getByLabel('Reason for deletion')).toHaveValue('Client requested closure');
  await expect(page.getByLabel('Last fixture command')).toHaveText('delete:CL-FIXTURE-0205:27:Client requested closure');
});

test('open accounts disable deletion before the attempt; a failed check leaves the server to decide', async ({ page }) => {
  await open(page);
  await page.locator('summary').filter({ hasText: 'Client actions' }).click();
  await page.getByRole('button', { name: 'Delete client', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toContainText('This client has 2 open accounts, so it cannot be deleted yet.');
  await dialog.getByLabel('Reason for deletion').fill('Client requested closure');
  await expect(dialog.getByRole('button', { name: 'Delete client', exact: true })).toBeDisabled();
  await page.keyboard.press('Escape');
  await open(page, '?accounts-unavailable&delete-error');
  await page.locator('summary').filter({ hasText: 'Client actions' }).click();
  await page.getByRole('button', { name: 'Delete client', exact: true }).click();
  await expect(dialog).toContainText('Open accounts could not be checked here.');
  await dialog.getByLabel('Reason for deletion').fill('Client requested closure');
  await dialog.getByRole('button', { name: 'Delete client', exact: true }).click();
  await expect(dialog).toContainText('Close all client accounts before deleting this client.');
});

test('deletion success returns to directory; deleted client and Admin have no delete action', async ({ page }) => {
  await open(page, '?accounts-closed');
  await page.locator('summary').filter({ hasText: 'Client actions' }).click();
  await page.getByRole('button', { name: 'Delete client', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Reason for deletion').fill('Client requested closure');
  await dialog.getByRole('button', { name: 'Delete client', exact: true }).click();
  await expect(page.getByText('Returned to client directory')).toBeVisible();
  await open(page, '?deleted');
  await expect(page.getByText('Client actions', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Edit profile', exact: true })).toHaveCount(0);
  await open(page, '', 'ADMIN');
  await expect(page.getByText('Client actions', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Edit profile', exact: true })).toHaveCount(0);
});

test('a failed search clears earlier rows and does not report a match count', async ({ page }) => {
  await open(page, '?list&search-error');
  await expect(page.getByText('1 matching relationship', { exact: false })).toBeVisible();
  await page.getByLabel('Search clients by ID, name or email').fill('Lim');
  await page.getByRole('button', { name: 'Search', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('The operation could not complete.');
  await expect(page.getByText('Search for “Lim” could not complete. No results are shown.')).toBeVisible();
  await expect(page.getByText('Lim, Daniel', { exact: true })).toHaveCount(0);
  await expect(page.getByText(/\d+ matching/)).toHaveCount(0);
  mkdirSync('output/playwright/client-cleanup', { recursive: true });
  await page.screenshot({ path: 'output/playwright/client-cleanup/search-failed.png', fullPage: true });
  await page.getByRole('button', { name: 'Reset search and filters' }).click();
  await expect(page.getByText('Lim, Daniel', { exact: true }).first()).toBeVisible();
  await expect(page.getByRole('alert')).toHaveCount(0);
});

test('accounts conceal storage reference while correct account selects history', async ({ page }) => {
  await open(page, '?tab=accounts');
  await expect(page.getByText('DEMO-SGD-0206', { exact: true })).toBeVisible();
  await expect(page.getByText('Account reference', { exact: true })).toHaveCount(0);
  await expect(page.getByText('internal-account-1', { exact: true })).toHaveCount(0);
  mkdirSync('output/playwright/client-cleanup', { recursive: true });
  await page.screenshot({ path: 'output/playwright/client-cleanup/accounts-desktop.png', fullPage: true });
  await page.getByRole('button', { name: 'Transactions for account DEMO-SGD-0206' }).click();
  await expect(page.getByLabel('Bank account')).toHaveValue('internal-account-1');
  await expect(page.getByLabel('Last fixture command')).toHaveText('history:internal-account-1');
});

for (const [width, height] of [[1440, 900], [390, 844]]) test(`transaction references and dates are clear at ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height });
  await open(page, '?tab=transactions');
  const same = page.getByRole('row').filter({ hasText: 'Same date deposit' });
  const different = page.getByRole('row').filter({ hasText: 'Later value date' });
  await expect(same).toContainText('Reference: REFERENCE-SAME-DATE');
  await expect(same.getByText(/Value date/)).toHaveCount(0);
  await expect(different).toContainText('Value date: 2026-10-09');
  await expect(page.getByText('Record reference', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('columnheader', { name: 'Booking date', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  mkdirSync('output/playwright/client-cleanup', { recursive: true });
  await page.screenshot({ path: `output/playwright/client-cleanup/transactions-${width}.png`, fullPage: true });
});

test('client directory retains client reference without a record version', async ({ page }) => {
  await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
    user: { id: 'fixture-session-user', name: 'Synthetic Agent', role: 'AGENT', status: 'ACTIVE' }, expiresAt: Date.now() + 3_600_000,
  } }));
  await page.goto('/tests/fixtures/client-cleanup.html?list');
  await expect(page.getByText('CL-FIXTURE-0205', { exact: true })).toBeVisible();
  await expect(page.getByText(/v27/)).toHaveCount(0);
});

test('mock public projections preserve internal ownership after edits', async ({ page }) => {
  await open(page);
  const result = await page.evaluate(async () => {
    const mockPath = '/src/api/mockClient.ts';
    const dataPath = '/src/api/mockData.ts';
    const { MockApiClient } = await import(mockPath);
    const { INITIAL_CLIENTS, INITIAL_USERS } = await import(dataPath);
    const api = new MockApiClient(INITIAL_USERS[2]);
    const clientId = INITIAL_CLIENTS[0].id;
    const first = await api.getClient(clientId);
    const changed = await api.updateClient(clientId, { firstName: 'Updated' }, first.version);
    const unchanged = await api.updateClient(clientId, { firstName: 'Updated' }, changed.version);
    const reloaded = await api.getClient(clientId);
    const listed = await api.listClients();
    const account = (await api.listAccounts(clientId))[0];
    const rows = await api.listTransactions(account.id);
    api.setCurrentUser(INITIAL_USERS[3]);
    let denied = false;
    try { await api.getClient(clientId); } catch (error: any) { denied = error.status === 403; }
    return { first, changed, unchanged, reloaded, listed, transactions: rows.items, denied };
  });
  for (const profile of [result.first, result.changed, result.unchanged, result.reloaded, ...result.listed.items]) {
    expect(profile).not.toHaveProperty('assignedAgentId');
    expect(profile).not.toHaveProperty('approvedOnboardingFacts');
  }
  expect(result.changed.firstName).toBe('Updated');
  expect(result.reloaded.firstName).toBe('Updated');
  expect(result.unchanged.version).toBe(result.changed.version);
  expect(result.denied).toBe(true);
  expect(result.transactions.length).toBeGreaterThan(0);
  for (const row of result.transactions) {
    expect(row).not.toHaveProperty('id');
    expect(row).not.toHaveProperty('clientId');
    expect(row).not.toHaveProperty('accountId');
    expect(row).not.toHaveProperty('snapshotTimestamp');
    expect(row.referenceId).toBeTruthy();
  }
});

test('client actions and deletion confirmation fit a narrow screen', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await open(page);
  await expect(page.getByText('Client ID', { exact: true })).toBeVisible();
  mkdirSync('output/playwright/client-cleanup', { recursive: true });
  await page.screenshot({ path: 'output/playwright/client-cleanup/profile-mobile.png', fullPage: true });
  await page.locator('summary').filter({ hasText: 'Client actions' }).click();
  await page.getByRole('button', { name: 'Delete client', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog.getByLabel('Reason for deletion')).toBeVisible();
  await expect(dialog.getByRole('button', { name: 'Cancel', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
  await page.screenshot({ path: 'output/playwright/client-cleanup/delete-mobile.png', fullPage: true });
  expect((await new AxeBuilder({ page }).analyze()).violations).toEqual([]);
});
