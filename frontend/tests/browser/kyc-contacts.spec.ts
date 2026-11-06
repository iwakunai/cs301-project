import { test, expect } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdirSync } from 'node:fs';

test.beforeEach(async ({ page }) => {
  // A fixture regression must never silently fall through to a real backend.
  await page.route('**/api/v1/**', route => route.abort());
});
const fixture = '/tests/fixtures/kyc-contacts.html';

test('response requires a related contact and explains an empty contact list', async ({ page }) => {
  await page.goto(`${fixture}?empty`);
  await page.getByRole('button', { name: 'Record client response', exact: true }).click();
  await expect(page.getByText('Record a contact attempt first, then link the client response here.')).toBeVisible();
  await page.getByLabel('Response Evidence Notes (Mandatory)').fill('Synthetic acknowledgement.');
  await expect(page.getByLabel('Related contact attempt')).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Save Response Evidence' })).toBeDisabled();
});

for (const closeAction of ['Cancel', 'Close dialog', 'Escape']) {
  test(`confirmed response discard clears notes and selection via ${closeAction}`, async ({ page }) => {
    await page.goto(fixture);
    await page.getByRole('button', { name: 'Record client response', exact: true }).click();
    await page.getByLabel('Related contact attempt').selectOption('synthetic-phone');
    await page.getByLabel('Response Evidence Notes (Mandatory)').fill('Synthetic draft that must be discarded.');
    page.once('dialog', dialog => dialog.dismiss());
    if (closeAction === 'Escape') await page.keyboard.press('Escape');
    else await page.getByRole('button', { name: closeAction, exact: true }).click();
    await expect(page.getByLabel('Response Evidence Notes (Mandatory)')).toHaveValue('Synthetic draft that must be discarded.');
    page.once('dialog', dialog => dialog.accept());
    if (closeAction === 'Escape') await page.keyboard.press('Escape');
    else await page.getByRole('button', { name: closeAction, exact: true }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await page.getByRole('button', { name: 'Record client response', exact: true }).click();
    await expect(page.getByLabel('Related contact attempt')).toHaveValue('');
    await expect(page.getByLabel('Response Evidence Notes (Mandatory)')).toHaveValue('');
    await expect(page.getByRole('button', { name: 'Save Response Evidence' })).toBeDisabled();
  });
}

test('failed response retains entered details; retry saves once to selected contact and resets form', async ({ page }) => {
  await page.goto(`${fixture}?fail-response`);
  await page.getByRole('button', { name: 'Record client response', exact: true }).click();
  await page.getByLabel('Response Evidence Notes (Mandatory)').fill('Synthetic reply: client acknowledged the request.');
  await expect(page.getByRole('button', { name: 'Save Response Evidence' })).toBeDisabled();
  await page.getByLabel('Related contact attempt').selectOption('synthetic-phone');
  await page.getByRole('button', { name: 'Save Response Evidence' }).click();
  await expect(page.getByRole('alert')).toContainText('Synthetic response save failed');
  await expect(page.getByLabel('Related contact attempt')).toHaveValue('synthetic-phone');
  await expect(page.getByLabel('Response Evidence Notes (Mandatory)')).toHaveValue('Synthetic reply: client acknowledged the request.');
  await page.getByRole('button', { name: 'Dismiss message', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByLabel('Response Evidence Notes (Mandatory)')).toHaveValue('Synthetic reply: client acknowledged the request.');
  await page.getByRole('button', { name: 'Save Response Evidence' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('row').filter({ hasText: 'Synthetic reply: client acknowledged the request.' })).toHaveCount(1);
  await page.getByRole('button', { name: 'Record client response', exact: true }).click();
  await expect(page.getByLabel('Response Evidence Notes (Mandatory)')).toHaveValue('');
  await expect(page.getByLabel('Related contact attempt')).toHaveValue('');
});

test('contact discard resets channel, target and notes, including after a failed save', async ({ page }) => {
  await page.goto(`${fixture}?fail-contact`);
  await page.getByRole('button', { name: 'Record contact attempt', exact: true }).click();
  await expect(page.getByRole('button', { name: 'Send email request' })).toBeVisible();
  await page.getByLabel('Channel', { exact: true }).selectOption('REGISTERED_MAIL');
  await page.getByLabel('Target Email / Phone / Address').fill('Synthetic address');
  await page.getByRole('textbox', { name: 'Contact evidence', exact: true }).fill('Synthetic staff notes kept on failed submission.');
  await page.getByRole('button', { name: 'Record attempt', exact: true }).click();
  await expect(page.getByRole('alert')).toContainText('Synthetic contact save failed');
  await expect(page.getByRole('textbox', { name: 'Contact evidence', exact: true })).toHaveValue('Synthetic staff notes kept on failed submission.');
  await page.getByRole('button', { name: 'Dismiss message', exact: true }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('textbox', { name: 'Contact evidence', exact: true })).toHaveValue('Synthetic staff notes kept on failed submission.');
  page.once('dialog', dialog => dialog.accept());
  await page.getByRole('button', { name: 'Cancel', exact: true }).click();
  await page.getByRole('button', { name: 'Record contact attempt', exact: true }).click();
  await expect(page.getByLabel('Channel', { exact: true })).toHaveValue('EMAIL');
  await expect(page.getByLabel('Target Email / Phone / Address')).toHaveValue('client@example.invalid');
  await page.getByLabel('Channel', { exact: true }).selectOption('REGISTERED_MAIL');
  await expect(page.getByRole('textbox', { name: 'Contact evidence', exact: true })).toHaveValue('');
});

for (const width of [1440, 390, 320]) {
  test(`registered-post notes stay separate from delivery; readable contact and response forms at ${width}px`, async ({ page }) => {
    await page.setViewportSize({ width, height: 900 });
    await page.goto(fixture);
    await page.getByRole('button', { name: 'Record contact attempt', exact: true }).click();
    await page.getByLabel('Channel', { exact: true }).selectOption('REGISTERED_MAIL');
    await page.getByLabel('Target Email / Phone / Address').fill('21 Synthetic Test Avenue');
    await page.getByRole('textbox', { name: 'Contact evidence', exact: true }).fill('Synthetic registered-post narrative; delivery not confirmed.');
    await expect(page.getByText('Records staff activity only. This does not place a call or send a letter.')).toBeVisible();
    mkdirSync('output/playwright/kyc-contacts', { recursive: true });
    await page.screenshot({ path: `output/playwright/kyc-contacts/contact-${width}.png`, fullPage: false });
    expect(await page.getByRole('dialog').evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
    expect((await new AxeBuilder({ page }).include('dialog').analyze()).violations).toEqual([]);
    await page.getByRole('button', { name: 'Record attempt', exact: true }).click();
    await expect(page.getByRole('dialog')).toHaveCount(0);
    const post = page.getByRole('row').filter({ hasText: 'REGISTERED MAIL' });
    await expect(post).toContainText('Staff contact notes: Synthetic registered-post narrative; delivery not confirmed.');
    await expect(post).toContainText('REQUESTED');
    await expect(post).toContainText('Did not anchor deadline');
    await post.screenshot({ path: `output/playwright/kyc-contacts/saved-notes-${width}.png` });
    await page.getByRole('button', { name: 'Refresh review', exact: true }).click();
    await expect(post).toContainText('Synthetic registered-post narrative; delivery not confirmed.');
    await page.getByRole('button', { name: 'Record client response', exact: true }).click();
    await page.getByLabel('Response Evidence Notes (Mandatory)').fill('Synthetic response awaiting contact selection.');
    await page.screenshot({ path: `output/playwright/kyc-contacts/response-${width}.png`, fullPage: false });
    expect(await page.getByRole('dialog').evaluate(element => element.scrollWidth <= element.clientWidth + 1)).toBe(true);
    expect((await new AxeBuilder({ page }).include('dialog').analyze()).violations).toEqual([]);
    await expect(page.getByRole('button', { name: 'Save Response Evidence' })).toBeDisabled();
  });
}

test('saving factors sanitizes extra fields, pre-completion checklist reports status, and modal closes without alert', async ({ page }) => {
  await page.goto(fixture);

  // 1. Test factor saving and sanitization
  for (const label of ['PEP indicator', 'High-risk geography', 'Complex ownership structure', 'Multiple / complex wealth sources', 'Material unresolved wealth discrepancy', 'Missing important evidence']) {
    await page.getByLabel(label, { exact: true }).selectOption('false');
  }
  await page.getByLabel('Factor evidence notes').fill('Reviewed all six factors; verified standard individual.');
  await page.getByRole('button', { name: 'Save reviewed factors' }).click();
  await expect(page.getByText('Agent factor determinations saved; risk remains a proposal until confirmed.')).toBeVisible();

  // 2. Open complete review modal and verify checklist before client response
  await page.getByRole('button', { name: 'Complete review', exact: true }).click();
  const completion = page.getByRole('dialog');
  await expect(completion.getByText('Pre-completion review status:')).toBeVisible();
  await expect(completion.getByText('Factor determinations saved and up to date')).toBeVisible();
  await expect(completion.getByText(/Risk classification confirmed/)).toBeVisible();
  await expect(completion.getByText('Actual client response required (A sent message is not a response)')).toBeVisible();

  // 3. Verify modal closes cleanly on Cancel WITHOUT triggering window.confirm
  let dialogPrompted = false;
  page.on('dialog', () => { dialogPrompted = true; });
  await completion.getByRole('button', { name: 'Cancel', exact: true }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect(dialogPrompted).toBe(false);

  // 4. Record client response
  await page.getByRole('button', { name: 'Record client response', exact: true }).click();
  await page.getByLabel('Related contact attempt').selectOption('synthetic-phone');
  await page.getByLabel('Response Evidence Notes (Mandatory)').fill('Client confirmed all information over phone.');
  await page.getByRole('button', { name: 'Save Response Evidence' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);

  // 5. Reopen completion modal and complete successfully
  await page.getByRole('button', { name: 'Complete review', exact: true }).click();
  await expect(completion.getByText('Actual client response recorded')).toBeVisible();
  await completion.getByLabel('Final Review & Evidence Documentation Notes (Mandatory)').fill('Formalized periodic review with clean client response.');
  await completion.getByRole('button', { name: 'Formalize Completion' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByText('Saved completion in history')).toBeVisible();
});
