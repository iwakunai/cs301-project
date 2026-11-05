import { expect, test } from '@playwright/test';

const fixture = '/tests/fixtures/cloud-security.html';

test('normal preview excludes the test toolbar', async ({ page }) => {
  await page.goto(fixture);
  await expect(page.getByRole('heading', { name: 'Sign-in & security', exact: true })).toBeVisible();
  await expect(page.getByText('Isolated synthetic Security UI — no AWS calls')).toHaveCount(0);
});

test('rejected password clears fields and focuses a readable error', async ({ page }) => {
  await page.goto(fixture);
  await page.getByLabel('Current password', { exact: true }).fill('SyntheticWrong!42');
  await page.getByLabel('New password', { exact: true }).fill('SyntheticReplacement!43');
  await page.getByLabel('Confirm new password', { exact: true }).fill('SyntheticReplacement!43');
  await page.getByRole('button', { name: 'Update password', exact: true }).click();
  await expect(page.getByRole('alert')).toHaveText('The current password was not accepted.');
  await expect(page.getByRole('alert')).toBeFocused();
  await expect(page.getByLabel('Current password', { exact: true })).toHaveValue('');
  await expect(page.getByLabel('New password', { exact: true })).toHaveValue('');
});

test('authenticator code resets on rejection, then successful replacement clears the key', async ({ page }) => {
  await page.goto(fixture);
  await page.getByRole('button', { name: 'Replace authenticator', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Replace your authenticator?' });
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button', { name: 'Prepare replacement' }).click();
  const code = page.getByLabel('Code from the new authenticator', { exact: true });
  await code.fill('000000');
  await page.getByRole('button', { name: 'Verify replacement', exact: true }).click();
  await expect(code).toHaveValue('');
  await expect(page.getByRole('alert')).toContainText('That code was not accepted');
  await code.fill('123456');
  await page.getByRole('button', { name: 'Verify replacement', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Security change completed' })).toBeVisible();
  await expect(page.getByLabel('Manual setup key')).toHaveCount(0);
});

test('session revocation is confirmed, and the current session remains', async ({ page }) => {
  await page.goto(fixture);
  await page.getByRole('button', { name: 'Sign out other sessions', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button', { name: 'Close dialog' }).press('Escape');
  await expect(dialog).not.toBeVisible();
  await expect(page.getByRole('button', { name: 'Sign out other sessions', exact: true })).toBeFocused();
  await page.getByRole('button', { name: 'Sign out other sessions', exact: true }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Sign out', exact: true }).click();
  await expect(page.getByRole('status').filter({ hasText: /^Your other CRM sessions were signed out\.$/ })).toBeVisible();
  await expect(page.getByText('Another CRM session', { exact: true })).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Sign out this session', exact: true })).toBeVisible();
});

for (const role of ['Root', 'Admin', 'Agent']) test(`${role} has the same own-account controls`, async ({ page }) => {
  await page.goto(fixture+'?qa=1');
  await page.getByRole('combobox', { name: 'Synthetic role' }).selectOption({ label: role });
  await expect(page.getByRole('button', { name: 'Update password', exact: true })).toBeEnabled();
  await expect(page.getByRole('button', { name: 'Replace authenticator', exact: true })).toBeEnabled();
});

test('expired verification disables sensitive controls', async ({ page }) => {
  await page.goto(fixture+'?qa=1');
  await page.getByRole('button', { name: 'Expired verification', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Update password', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Replace authenticator', exact: true })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Confirm identity again', exact: true })).toBeEnabled();
});

for (const width of [320,390]) test(`security layout fits ${width}px`, async ({ page }) => {
  await page.setViewportSize({ width, height: 844 });
  await page.goto(fixture);
  await expect(page.getByRole('heading', { name: 'Sign-in & security', exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
});


test('assessment account keeps password/session controls and shows operator recovery without MFA setup', async ({ page }) => {
  await page.goto(fixture+'?assessment=1');
  await expect(page.getByRole('button',{name:'Update password',exact:true})).toBeEnabled();
  await expect(page.getByRole('button',{name:'Replace authenticator',exact:true})).toHaveCount(0);
  await expect(page.getByText('This assessment account signs in with a password.',{exact:false})).toBeVisible();
  await expect(page.getByText('Email recovery is not available for these testing addresses.',{exact:false})).toBeVisible();
  await expect(page.getByRole('button',{name:'Sign out this session',exact:true})).toBeVisible();
});
