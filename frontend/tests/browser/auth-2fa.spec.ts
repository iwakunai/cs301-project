import { expect, test, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdirSync } from 'node:fs';

type State = { signedIn: boolean; pending: boolean; nextStep: string; verify: string; duration: number; idleDuration: number; role: string; recovery: boolean; requests: Array<{ path: string; body: any; activityHeader?: string }> };
async function mockAuth(page: Page, overrides: Partial<State> = {}) {
  const state: State = { signedIn: false, pending: false, nextStep: 'TOTP', verify: 'success', duration: 180000, idleDuration: 900000, role: 'ROOT', recovery: false, requests: [], ...overrides };
  const session = () => ({ user: { id: 'synthetic-staff', name: 'Synthetic Staff', email: 'staff@example.test', role: state.role, status: 'ACTIVE' }, expiresAt: Date.now() + 3600000, idleExpiresAt: Date.now() + state.idleDuration, absoluteExpiresAt: Date.now() + 3600000, authenticatedAt: Date.now(), serverTime: Date.now() });
  await page.route('**/api/v1/**', async route => {
    const path = new URL(route.request().url()).pathname.replace('/api/v1', '');
    const body = route.request().postDataJSON(); state.requests.push({ path, body, activityHeader: route.request().headers()['x-user-activity'] });
    const deny = (code = 'UNAUTHENTICATED', status = 401, message = 'Sign in again.') => route.fulfill({ status, json: { detail: { code, message } } });
    const pending = () => route.fulfill({ json: { nextStep: state.nextStep, expiresAt: Date.now() + state.duration, serverTime: Date.now(), maskedEmail: 's***@example.test', methods: ['TOTP', 'RECOVERY_CODE'] } });
    if (path === '/auth/session') return state.signedIn ? route.fulfill({ json: session() }) : deny();
    if (path === '/auth/login/challenge') return state.pending ? pending() : deny('CHALLENGE_INVALID');
    if (path === '/auth/login/start') { state.pending = true; return pending(); }
    if (path === '/auth/login/setup' || path === '/auth/mfa/setup') return route.fulfill({ json: { secret: 'SYNTHETICSETUPKEY', otpauthUri: 'otpauth://totp/Scrooge:staff?secret=SYNTHETICSETUPKEY&issuer=Scrooge', expiresAt: Date.now() + 180000 } });
    if (path === '/auth/login/cancel') { state.pending = false; return route.fulfill({ status: 204 }); }
    if (path === '/auth/login/verify') {
      if (state.verify === 'wrong') return deny('INVALID_CODE', 401, 'That code was not accepted. Try a current code.');
      if (state.verify === 'throttle') return route.fulfill({ status: 429, headers: { 'Retry-After': '3' }, json: { detail: { code: 'AUTH_THROTTLED', message: 'Too many attempts.' } } });
      if (state.verify === 'expired') { state.pending = false; return deny('CHALLENGE_EXPIRED', 401, 'The sign-in challenge expired. Start again.'); }
      state.signedIn = true; state.pending = false;
      if (state.verify === 'lost') return route.abort('failed');
      return route.fulfill({ json: { ...session(), ...(state.recovery ? { recoveryCodes: ['RECOVERY-001', 'RECOVERY-002'] } : {}) } });
    }
    if (path === '/auth/logout') { state.signedIn = false; return route.fulfill({ status: 204 }); }
    if (path === '/auth/activity' || path === '/auth/reauthenticate') return route.fulfill({ json: session() });
    if (path === '/auth/sessions') return route.fulfill({ json: { sessions: [{ id: 'opaque-session-id', current: true, createdAt: Date.now(), expiresAt: Date.now() + 3600000, idleExpiresAt: Date.now() + 900000 }] } });
    if (path === '/auth/recovery-codes' || path === '/auth/mfa/confirm') return route.fulfill({ json: { recoveryCodes: ['RECOVERY-003', 'RECOVERY-004'], notice: 'Save the replacement codes.' } });
    if (path === '/auth/forgot-password' || path === '/auth/change-password' || path.startsWith('/auth/sessions/')) return route.fulfill({ status: 204 });
    return route.fulfill({ json: path === '/users' ? [] : {} });
  }); return state;
}
async function firstFactor(page: Page) {
  await page.goto('/'); await page.getByLabel('Staff email', { exact: true }).fill('staff@example.test'); await page.getByLabel('Password', { exact: true }).fill('synthetic-password-only'); await page.getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(page.getByRole('heading', { name: /Verify it/ })).toBeVisible();
}

test('password-first, leading-zero paste, explicit verify, no sensitive storage', async ({ page }) => {
  const state = await mockAuth(page); await page.goto('/'); await expect(page.getByLabel('Authenticator code', { exact: true })).toHaveCount(0); await firstFactor(page);
  expect(state.requests.find(request => request.path === '/auth/login/start')?.body).toEqual({ email: 'staff@example.test', password: 'synthetic-password-only' });
  const code = page.getByLabel('Authenticator code', { exact: true }); await expect(code).toBeFocused(); await code.fill('012 345'); await expect(code).toHaveValue('012345');
  expect(state.requests.filter(request => request.path === '/auth/login/verify')).toHaveLength(0);
  await page.getByRole('button', { name: 'Verify and sign in', exact: true }).click(); await expect(page).toHaveURL(/#staff$/);
  expect(state.requests.find(request => request.path === '/auth/login/verify')?.body).toEqual({ code: '012345', method: 'TOTP' });
  expect(await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }))).not.toMatch(/synthetic-password|012345/);
});
test('wrong code clears input and restores focus', async ({ page }) => {
  await mockAuth(page, { verify: 'wrong' }); await firstFactor(page); await page.getByLabel('Authenticator code', { exact: true }).fill('111111'); await page.getByRole('button', { name: 'Verify and sign in' }).click(); await expect(page.getByRole('alert')).toContainText('not accepted'); await expect(page.getByLabel('Authenticator code', { exact: true })).toHaveValue(''); await expect(page.getByLabel('Authenticator code', { exact: true })).toBeFocused();
});
test('server cooldown disables retry until retry-after elapses', async ({ page }) => {
  await mockAuth(page, { verify: 'throttle' }); await firstFactor(page); await page.getByLabel('Authenticator code', { exact: true }).fill('111111'); await page.getByRole('button', { name: 'Verify and sign in' }).click(); await expect(page.getByText(/Try again in 3 seconds/)).toBeVisible(); await page.getByLabel('Authenticator code', { exact: true }).fill('222222'); await expect(page.getByRole('button', { name: 'Verify and sign in' })).toBeDisabled(); await expect(page.getByRole('button', { name: 'Verify and sign in' })).toBeEnabled({ timeout: 5000 });
});
test('refresh restores pending challenge and change account cancels', async ({ page }) => {
  const state = await mockAuth(page, { pending: true }); await page.goto('/'); await expect(page.getByRole('heading', { name: /Verify it/ })).toBeVisible(); await page.reload(); await expect(page.getByRole('heading', { name: /Verify it/ })).toBeVisible(); await page.getByRole('button', { name: 'Change account / start again' }).click(); await expect(page.getByLabel('Staff email', { exact: true })).toBeVisible(); expect(state.pending).toBe(false); await expect(page.getByLabel('Password', { exact: true })).toHaveValue('');
});
test('local challenge expiry returns to credentials', async ({ page }) => {
  await mockAuth(page, { pending: true, duration: 1500 }); await page.goto('/'); await expect(page.getByRole('heading', { name: /Verify it/ })).toBeVisible(); await expect(page.getByLabel('Staff email', { exact: true })).toBeVisible({ timeout: 5000 }); await expect(page.getByRole('status')).toContainText('expired');
});
test('server expiry returns to credentials', async ({ page }) => {
  await mockAuth(page, { verify: 'expired' }); await firstFactor(page); await page.getByLabel('Authenticator code', { exact: true }).fill('111111'); await page.getByRole('button', { name: 'Verify and sign in' }).click(); await expect(page.getByLabel('Staff email', { exact: true })).toBeVisible();
});
test('lost success checks outcome without resubmitting code', async ({ page }) => {
  const state = await mockAuth(page, { verify: 'lost' }); await firstFactor(page); await page.getByLabel('Authenticator code', { exact: true }).fill('012345'); await page.getByRole('button', { name: 'Verify and sign in' }).click(); await expect(page.getByRole('button', { name: 'Check sign-in status' })).toBeVisible(); await page.getByRole('button', { name: 'Check sign-in status' }).click(); await expect(page).toHaveURL(/#staff$/); expect(state.requests.filter(request => request.path === '/auth/login/verify')).toHaveLength(1);
});
test('recovery method submits separately', async ({ page }) => {
  const state = await mockAuth(page); await firstFactor(page); await page.getByRole('button', { name: 'Use a recovery code', exact: true }).click(); await page.getByLabel('Recovery code', { exact: true }).fill('RECOVERY-001'); await page.getByRole('button', { name: 'Verify and sign in' }).click(); await expect(page).toHaveURL(/#staff$/); expect(state.requests.find(request => request.path === '/auth/login/verify')?.body.method).toBe('RECOVERY_CODE');
});
test('new staff setup verifies then displays recovery codes once', async ({ page }) => {
  await mockAuth(page, { nextStep: 'SETUP', recovery: true }); await page.goto('/'); await page.getByLabel('Staff email', { exact: true }).fill('staff@example.test'); await page.getByLabel('Password', { exact: true }).fill('synthetic-password-only'); await page.getByRole('button', { name: 'Continue', exact: true }).click(); await page.getByRole('button', { name: 'Set up authenticator', exact: true }).click(); await expect(page.getByLabel('Manual setup key')).toHaveValue('SYNTHETICSETUPKEY'); await page.getByLabel('Authenticator code', { exact: true }).fill('012345'); await page.getByRole('button', { name: 'Verify and enable authenticator' }).click(); await expect(page.getByRole('heading', { name: 'Save your recovery codes' })).toBeVisible(); await expect(page.getByRole('button', { name: 'Continue', exact: true })).toBeDisabled(); await page.getByRole('checkbox').check(); await page.getByRole('button', { name: 'Continue', exact: true }).click(); await expect(page).toHaveURL(/#staff$/);
});
test('password help explains distinct lost authenticator recovery', async ({ page }) => {
  const state = await mockAuth(page); await page.goto('/'); await page.getByRole('button', { name: 'Need help signing in?' }).click(); await expect(page.getByText(/Lost your authenticator too/)).toBeVisible(); await page.getByLabel('Staff email', { exact: true }).fill('unknown@example.test'); await page.getByRole('button', { name: 'Request reset link' }).click(); await expect(page.getByRole('status')).toContainText('If this account'); expect(state.requests.find(request => request.path === '/auth/forgot-password')?.body).toEqual({ email: 'unknown@example.test' });
});
test('security settings require recent verification before setup', async ({ page }) => {
  const state = await mockAuth(page, { signedIn: true, role: 'AGENT' }); await page.goto('/#security'); await expect(page.getByRole('heading', { name: 'Sign-in & security' })).toBeVisible(); await expect(page.getByRole('button', { name: 'Replace authenticator', exact: true })).toBeDisabled(); await page.getByLabel('Current password', { exact: true }).fill('synthetic-password-only'); await page.getByLabel('Authenticator or recovery code').fill('012345'); await page.getByRole('button', { name: 'Verify identity' }).click(); await page.getByRole('button', { name: 'Replace authenticator', exact: true }).click(); await expect(page.getByLabel('Manual setup key')).toHaveValue('SYNTHETICSETUPKEY'); expect(state.requests.some(request => request.path === '/auth/mfa/setup')).toBe(true);
});
test('logout invalidates another tab without storage', async ({ page, context }) => {
  await mockAuth(page, { signedIn: true }); await page.goto('/#security'); const second = await context.newPage(); await mockAuth(second, { signedIn: true }); await second.goto('/#security'); await expect(second.getByRole('heading', { name: 'Sign-in & security' })).toBeVisible(); await page.getByRole('button', { name: 'Sign out', exact: true }).first().click(); await expect(second.getByRole('heading', { name: 'Sign in to your workspace' })).toBeVisible();
});
test('desktop and 390/320px MFA pass axe, keyboard and rendering checks', async ({ page }) => {
  mkdirSync('output/playwright/auth-2fa', { recursive: true }); await mockAuth(page, { pending: true });
  for (const width of [1440, 390, 320]) {
    await page.setViewportSize({ width, height: 900 }); await page.goto('/'); const input = page.getByLabel('Authenticator code', { exact: true }); await expect(input).toBeFocused(); await input.fill('012345'); await input.press('Home'); await input.press('Delete'); await expect(input).toHaveValue('12345'); expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true); const results = await new AxeBuilder({ page }).include('.login-form-wrap').analyze(); expect(results.violations).toEqual([]); await page.screenshot({ path: `output/playwright/auth-2fa/mfa-${width}.png`, fullPage: true });
  }
});
test('idle warning continues only through explicit user activity header', async ({ page }) => {
  const state = await mockAuth(page, { signedIn: true, idleDuration: 90000 }); await page.goto('/#security');
  await expect(page.getByRole('complementary', { name: 'Session ending soon' })).toBeVisible();
  expect(state.requests.filter(request => request.path === '/auth/activity')).toHaveLength(0);
  await page.getByRole('button', { name: 'Continue working' }).click();
  await expect.poll(() => state.requests.filter(request => request.path === '/auth/activity').length).toBe(1);
  expect(state.requests.find(request => request.path === '/auth/activity')?.activityHeader).toBe('1');
});
test('background session reads do not send activity and trusted interaction is throttled', async ({ page }) => {
  await page.clock.install();
  const state = await mockAuth(page, { signedIn: true }); await page.goto('/#security');
  await expect(page.getByRole('heading', { name: 'Sign-in & security' })).toBeVisible();
  await page.clock.fastForward(61000);
  expect(state.requests.filter(request => request.path === '/auth/activity')).toHaveLength(0);
  await page.getByRole('heading', { name: 'Sign-in & security' }).click();
  await expect.poll(() => state.requests.filter(request => request.path === '/auth/activity').length).toBe(1);
  await page.getByRole('heading', { name: 'Sign-in & security' }).click();
  expect(state.requests.filter(request => request.path === '/auth/activity')).toHaveLength(1);
});
test('expired recovery method is cleared before another account authenticator setup', async ({ page }) => {
  const state = await mockAuth(page, { pending: true, duration: 1500 }); await page.goto('/');
  await page.getByRole('button', { name: 'Use a recovery code', exact: true }).click();
  await expect(page.getByLabel('Recovery code', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Staff email', { exact: true })).toBeVisible({ timeout: 5000 });
  state.nextStep = 'SETUP'; state.duration = 180000;
  await page.getByLabel('Staff email', { exact: true }).fill('another@example.test');
  await page.getByLabel('Password', { exact: true }).fill('synthetic-password-only');
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
  await page.getByRole('button', { name: 'Set up authenticator', exact: true }).click();
  await expect(page.getByLabel('Authenticator code', { exact: true })).toBeVisible();
  await expect(page.getByLabel('Recovery code', { exact: true })).toHaveCount(0);
  await page.getByLabel('Authenticator code', { exact: true }).fill('012345');
  await page.getByRole('button', { name: 'Verify and enable authenticator' }).click();
  await expect(page).toHaveURL(/#staff$/);
  expect(state.requests.find(request => request.path === '/auth/login/verify')?.body.method).toBe('TOTP');
});
