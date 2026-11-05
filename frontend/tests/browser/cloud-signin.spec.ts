import { expect, test } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdirSync } from 'node:fs';

const fixture = '/tests/fixtures/cloud-signin.html';
test.beforeEach(async ({ page }) => {
  // A fixture regression must not send real cloud/API requests.
  await page.route('https://**/*', route => route.abort());
  await page.route('**/api/v1/**', route => route.abort());
});
async function password(page: import('@playwright/test').Page, query = '') {
  await page.goto(fixture+query);
  await page.getByLabel('Staff email', { exact: true }).fill('staff@example.test');
  await page.getByLabel('Password', { exact: true }).fill('SyntheticPassword!42');
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
}
for (const role of ['AGENT','ADMIN','ROOT']) test(`${role}: password then MFA then SQL-backed session`, async ({ page }) => {
  await password(page, '?role='+role);
  await expect(page.getByRole('heading', { name: 'Verify it’s you' })).toBeVisible();
  expect(await page.evaluate(() => Object.keys(sessionStorage).filter(key => key.startsWith('CognitoSignInState.')))).toEqual([]);
  await page.getByLabel('Authenticator code', { exact: true }).fill('012 345');
  await page.getByRole('button', { name: 'Verify and sign in' }).click();
  await expect(page.getByRole('heading', { name: `Synthetic ${role} workspace` })).toBeVisible();
  const stored = await page.evaluate(() => ({ local: JSON.stringify(localStorage), tab: JSON.stringify(sessionStorage) }));
  expect(stored.local).not.toMatch(/SyntheticPassword|012345|synthetic-refresh|eyJ/);
  expect(stored.tab).toContain('synthetic-refresh-only');
  expect(stored.tab).not.toMatch(/SyntheticPassword|012345|\.accessToken|\.idToken|eyJ/);
});
test('password rejected before authenticator page', async ({ page }) => {
  await password(page,'?scenario=wrong-password');
  await expect(page.getByRole('alert')).toContainText('Sign-in was not accepted');
  await expect(page.getByLabel('Authenticator code', { exact: true })).toHaveCount(0);
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
});
test('wrong code clears all slots and retry works', async ({ page }) => {
  await password(page); const code = page.getByLabel('Authenticator code', { exact: true });
  await code.fill('000000'); await page.getByRole('button', { name: 'Verify and sign in' }).click();
  await expect(page.getByRole('alert')).toContainText('That code was not accepted');
  await expect(code).toHaveValue(''); await expect(code).toBeFocused();
  await code.fill('123456'); await page.getByRole('button', { name: 'Verify and sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Synthetic AGENT workspace' })).toBeVisible();
});
test('first sign-in enrolls an authenticator before granting access', async ({ page }) => {
  await password(page,'?scenario=setup');
  await expect(page.getByRole('heading', { name: 'Set up your authenticator' })).toBeVisible();
  await expect(page.getByRole('img', { name: 'Authenticator setup QR code' })).toBeVisible();
  await expect(page.getByLabel('Manual setup key')).toHaveValue('ABCDEFGHIJKLMNOPQRSTUVWXYZ234567');
  await page.getByLabel('Authenticator code', { exact: true }).fill('123456');
  await page.getByRole('button', { name: 'Verify and sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Synthetic AGENT workspace' })).toBeVisible();
  await expect(page.getByLabel('Manual setup key')).toHaveCount(0);
});
test('temporary password change still requires MFA', async ({ page }) => {
  await password(page,'?scenario=new-password');
  await expect(page.getByRole('heading', { name: 'Set your staff password' })).toBeVisible();
  await page.getByLabel('New password', { exact: true }).fill('SyntheticNewPassword!42');
  await page.getByLabel('Confirm new password', { exact: true }).fill('SyntheticNewPassword!42');
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page.getByRole('heading', { name: 'Verify it’s you' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Synthetic AGENT workspace' })).toHaveCount(0);
});
for (const scenario of ['no-mfa','disabled','expired']) test(`${scenario}: fail closed`, async ({ page }) => {
  await password(page,'?scenario='+scenario);
  if (scenario !== 'no-mfa') { await page.getByLabel('Authenticator code', { exact: true }).fill('123456'); await page.getByRole('button', { name: 'Verify and sign in' }).click(); }
  await expect(page.getByRole('alert')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Synthetic AGENT workspace' })).toHaveCount(0);
  await expect(page.getByLabel('Staff email', { exact: true })).toBeVisible();
});
test('password recovery retains authenticator requirement and clears secrets', async ({ page }) => {
  await page.goto(fixture);
  await page.getByRole('button', { name: 'Need help signing in?' }).click();
  await page.getByLabel('Staff email', { exact: true }).fill('staff@example.test');
  await page.getByRole('button', { name: 'Send reset code' }).click();
  await expect(page.getByRole('status')).toContainText('If your account');
  await page.getByLabel('Password reset code', { exact: true }).fill('123456');
  await page.getByLabel('New password', { exact: true }).fill('SyntheticNewPassword!42');
  await page.getByLabel('Confirm new password', { exact: true }).fill('SyntheticNewPassword!42');
  await page.getByRole('button', { name: 'Update password' }).click();
  await expect(page.getByRole('status')).toContainText('Sign in with your new password and authenticator');
  await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
});
test('pending challenge expires to the password screen', async ({ page }) => {
  await page.clock.install(); await password(page);
  await expect(page.getByLabel('Authenticator code', { exact: true })).toBeVisible();
  await page.clock.fastForward(180001);
  await expect(page.getByRole('status')).toContainText('This sign-in expired');
  await expect(page.getByLabel('Staff email', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Authenticator code', { exact: true })).toHaveCount(0);
  expect(await page.evaluate(() => Object.keys(sessionStorage).filter(key => key.startsWith('CognitoSignInState.')))).toEqual([]);
});
test('fresh reauthentication returns to security after password and MFA', async ({ page }) => {
  await page.addInitScript(() => sessionStorage.setItem('crm.cognito.reauthenticate','#security'));
  await password(page); await page.getByLabel('Authenticator code', { exact: true }).fill('123456');
  await page.getByRole('button', { name: 'Verify and sign in' }).click();
  await expect(page.getByRole('heading', { name: 'Synthetic AGENT workspace' })).toBeVisible();
  await expect(page).toHaveURL(/#security$/);
});
for (const width of [320,390]) test(`setup and recovery fit ${width}px`, async ({ page }) => {
  mkdirSync('output/playwright/cloud-signin', { recursive: true });
  await page.setViewportSize({ width, height: 900 }); await password(page,'?scenario=setup');
  await expect(page.getByLabel('Manual setup key')).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect((await new AxeBuilder({ page }).include('.login-form-wrap').analyze()).violations).toEqual([]);
  await page.screenshot({ path: `output/playwright/cloud-signin/setup-${width}.png`, fullPage: true });
  await page.getByRole('button', { name: 'Back to sign in', exact: true }).click();
  await expect(page.getByLabel('Manual setup key')).toHaveCount(0);
  await page.getByRole('button', { name: 'Need help signing in?' }).click();
  await page.getByRole('button', { name: 'Send reset code' }).click();
  await expect(page.getByLabel('Password reset code', { exact: true })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
  expect((await new AxeBuilder({ page }).include('.login-form-wrap').analyze()).violations).toEqual([]);
  await page.screenshot({ path: `output/playwright/cloud-signin/recovery-${width}.png`, fullPage: true });
});
test('cancel clears setup; keyboard and responsive layouts stay accessible', async ({ page }) => {
  mkdirSync('output/playwright/cloud-signin', { recursive: true });
  for (const width of [1440,390,320]) {
    await page.setViewportSize({ width, height: 900 }); await password(page);
    const code = page.getByLabel('Authenticator code', { exact: true }); await expect(code).toBeFocused();
    await code.fill('012345'); await code.press('Home'); await code.press('Delete'); await expect(code).toHaveValue('12345');
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    expect((await new AxeBuilder({ page }).include('.login-form-wrap').analyze()).violations).toEqual([]);
    await page.screenshot({ path: `output/playwright/cloud-signin/mfa-${width}.png`, fullPage: true });
    await page.getByRole('button', { name: 'Back to sign in', exact: true }).click();
    await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
    await page.screenshot({ path: `output/playwright/cloud-signin/login-${width}.png`, fullPage: true });
  }
});
