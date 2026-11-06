import { test, expect, type Page } from '@playwright/test';
import { createHmac, createHash } from 'node:crypto';
import { mkdirSync, readFileSync } from 'node:fs';
import { resolve, join } from 'node:path';

// Published synthetic local fixtures only. These tests use the genuine HTTP API
// and isolated QA runtime; no API responses or extraction jobs are mocked.
const artifacts = resolve('output/playwright/evidence-risk');
mkdirSync(artifacts, { recursive: true });
test.use({ actionTimeout: 15_000 });
function totp() {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits = [...'JBSWY3DPEHPK3PXP'].map(c => alphabet.indexOf(c).toString(2).padStart(5, '0')).join('');
  const key = Buffer.from(bits.match(/.{8}/g)!.map(byte => parseInt(byte, 2)));
  const counter = Buffer.alloc(8); counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const hash = createHmac('sha1', key).update(counter).digest();
  return String((hash.readUInt32BE(hash.at(-1)! & 15) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}
async function signIn(page: Page) {
  await page.goto('/');
  await page.getByLabel('Staff email').fill('sarah.jenkins@staff.scroogebank.internal');
  await page.getByLabel('Password', { exact: true }).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();
  for (let attempt = 0; attempt < 2; attempt++) {
    await page.getByLabel('Authenticator code').fill(totp());
    const response = page.waitForResponse(r => r.url().endsWith('/auth/login/verify') && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Verify and sign in' }).click();
    if ((await response).ok()) break;
    // Respect the one-use server TOTP rule, including another QA session.
    await page.waitForTimeout(30_050 - Date.now() % 30_000);
  }
  await expect(page.locator('#workspace-main')).toBeVisible();
}
async function go(page: Page, id: string, tab: string) {
  await page.goto(`/#client/${id}/${tab}`);
  await expect(page.locator('[aria-busy=true]')).toHaveCount(0);
  await expect(page.locator('#workspace-main')).toBeVisible();
}
async function record(page: Page, id: string, suffix: string) {
  const response = await page.request.get(`/api/v1/clients/${id}${suffix}`);
  expect(response.ok()).toBe(true);
  return response.json();
}
async function screenshot(page: Page, name: string) {
  await page.screenshot({ path: join(artifacts, `${name}.png`), fullPage: true });
}

test('exact original OCR stays a human candidate; KYC milestones require saved determinations and actual response', async ({ page, context }) => {
  test.setTimeout(300_000);
  await signIn(page);
  await page.goto('/#clients');
  await page.getByRole('button', { name: 'Add client', exact: true }).click();
  const create = page.getByRole('dialog');
  const stamp = Date.now();
  await create.getByLabel(/^First Name/).fill('Evidence');
  await create.getByLabel(/^Last Name/).fill('Review');
  await create.getByLabel(/^Date of Birth/).fill('1990-04-15');
  await create.getByLabel('Email address').fill(`evidence.${stamp}@synthetic.example`);
  await create.getByLabel(/^Mobile Number/).fill('+65' + String(stamp).slice(-8));
  await create.getByLabel(/^Residential Address/).fill('10 Synthetic Evidence Avenue');
  await create.getByLabel(/^Postal Code/).fill('018888');
  await create.getByLabel('State / region').fill('Singapore');
  await create.getByRole('button', { name: 'Save & Open Client 360' }).click();
  await expect(create).toHaveCount(0);
  const clientId = new URL(page.url()).hash.split('/')[1];
  expect(clientId).toBeTruthy();
  // Feature 2 remains an explicit command independent of evidence approval.
  await page.getByRole('button', { name: 'Verify identity', exact: true }).click();
  await page.getByLabel('Verification Notes & Evidence Reference (Mandatory)').fill('Synthetic QA identity originals inspected; this does not approve onboarding evidence.');
  await page.getByRole('button', { name: 'Confirm Verification' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  const originalProfile = await record(page, clientId, '');

  await go(page, clientId, 'evidence');
  await expect(page.getByRole('heading', { name: 'Evidence & onboarding', exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Upload document', exact: true }).click();
  const upload = page.getByRole('dialog');
  await upload.getByLabel('Select document').setInputFiles(resolve('../Scrooge-CRM-Demo-Pack/01-client-documents/CL-2026-0204-Amelia-Tan/01-passport.png'));
  await upload.getByLabel('Document category for 01-passport.png').selectOption('PASSPORT');
  await upload.getByRole('button', { name: 'Upload document', exact: true }).click();
  await expect(upload).toHaveCount(0);
  await expect.poll(async () => {
    const review = await record(page, clientId, '/onboarding');
    return review.activeOcrJobs[0]?.status;
  }, { timeout: 90_000, intervals: [1000, 2000] }).toBe('COMPLETED');
  await page.getByRole('button', { name: 'Refresh review' }).click();
  const extracted = await record(page, clientId, '/onboarding');
  const candidates = extracted.activeOcrJobs.flatMap((job: any) => job.extractions);
  expect(candidates.length).toBeGreaterThan(0);
  expect(candidates.every((candidate: any) => candidate.disposition === 'PENDING_REVIEW' && candidate.candidateId && candidate.sourceSha256 && candidate.sourceVersion)).toBe(true);
  const afterOcr = await record(page, clientId, '');
  expect([afterOcr.firstName, afterOcr.lastName, afterOcr.email, afterOcr.version]).toEqual([originalProfile.firstName, originalProfile.lastName, originalProfile.email, originalProfile.version]);
  await page.getByRole('button', { name: 'Approve evidence review' }).click();
  await expect(page.getByText('Explicitly resolve every pending candidate before approving onboarding.')).toBeVisible();
  await screenshot(page, 'ocr-pending-human-review');
  await page.getByRole('button', { name: 'Inspect original', exact: true }).first().click();
  // The local exact-original endpoint deliberately uses attachment disposition.
  // Verify the actual browser download against the supplied source bytes.
  const originalDownload = page.waitForEvent('download', { timeout: 15_000 });
  await page.getByRole('link', { name: 'Open original in a new tab' }).click();
  const original = await originalDownload;
  const savedOriginal = join(artifacts, 'downloaded-synthetic-passport.png');
  await original.saveAs(savedOriginal);
  const digest = (path: string) => createHash('sha256').update(readFileSync(path)).digest('hex');
  expect(digest(savedOriginal)).toBe(digest(resolve('../Scrooge-CRM-Demo-Pack/01-client-documents/CL-2026-0204-Amelia-Tan/01-passport.png')));
  await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).click();
  const first = page.locator('.review-candidate').first();
  await first.getByRole('combobox').selectOption('REJECTED');
  await first.getByRole('textbox').fill('Synthetic evidence belongs to a different fictional applicant.');
  expect((await record(page, clientId, '/onboarding')).activeOcrJobs.flatMap((job: any) => job.extractions).every((candidate: any) => candidate.disposition === 'PENDING_REVIEW')).toBe(true);
  await first.getByText('Candidate provenance', { exact: true }).click();
  await expect(first.getByText('Original SHA-256', { exact: true })).toBeVisible();
  await screenshot(page, 'unsaved-candidate-with-provenance');

  // A genuine concurrent-tab update must retain the server version guard.
  const stale = await context.newPage();
  await go(stale, clientId, 'evidence');
  await expect(stale.getByRole('button', { name: 'Save declarations' })).toBeVisible();
  for (const target of [page, stale]) {
    await target.getByLabel(/^Source of funds/).fill('Synthetic employment income for an isolated QA client.');
    await target.getByLabel(/^Source of wealth/).fill('Synthetic accumulated employment savings.');
    await target.getByLabel(/^Declaration review notes/).fill('Reviewed synthetic declarations; this applicant needs their own supporting originals.');
  }
  await page.getByRole('button', { name: 'Save declarations' }).click();
  await expect(page.getByText('Declarations and category-specific checklist recorded for review.')).toBeVisible();
  const staleResponse = stale.waitForResponse(r => r.url().endsWith('/onboarding/declarations') && r.request().method() === 'PUT');
  await stale.getByRole('button', { name: 'Save declarations' }).click();
  expect((await staleResponse).status()).toBe(409);
  await expect(stale.getByText('The record changed. Refresh before deciding.')).toBeVisible();
  await screenshot(stale, 'genuine-concurrent-review-conflict');
  await stale.close();

  await go(page, clientId, 'kyc');
  await expect(page.getByRole('heading', { name: 'Risk & KYC review' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save reviewed factors' })).toBeDisabled();
  await expect(page.getByRole('button', { name: 'Confirm risk classification' })).toBeDisabled();
  for (const label of ['PEP indicator', 'High-risk geography', 'Complex ownership structure', 'Multiple / complex wealth sources', 'Material unresolved wealth discrepancy', 'Missing important evidence']) {
    await page.getByLabel(label, { exact: true }).selectOption(label === 'Missing important evidence' ? 'true' : 'false');
  }
  await page.getByLabel('Factor evidence notes').fill('Synthetic Agent review of current approved profile and incomplete original-evidence checklist.');
  expect((await record(page, clientId, '/kyc')).riskAssessment.isProvisional).toBe(true);
  await expect(page.getByText('Awaiting explicit staff decision')).toBeVisible();
  await screenshot(page, 'factor-drafts-before-save');
  await page.getByRole('button', { name: 'Save reviewed factors' }).click();
  await expect(page.getByText('Agent factor determinations saved; risk remains a proposal until confirmed.')).toBeVisible();
  const saved = await record(page, clientId, '/kyc');
  expect(saved.riskAssessment.isProvisional).toBe(false);
  expect(saved.riskAssessment.isConfirmedByStaff).toBe(false);
  await page.getByRole('button', { name: 'Confirm risk classification' }).click();
  const riskDialog = page.getByRole('dialog');
  await expect(riskDialog.getByRole('button', { name: 'Confirm Risk Band' })).toBeDisabled();
  await riskDialog.getByLabel('Mandatory Confirmation / Override Justification').fill('Reviewed the current synthetic factors and accepted the explainable prototype-policy suggestion.');
  await riskDialog.getByRole('button', { name: 'Confirm Risk Band' }).click();
  await expect(riskDialog).toHaveCount(0);
  expect((await record(page, clientId, '/kyc')).riskAssessment.isConfirmedByStaff).toBe(true);
  await expect(page.getByText('A sent message is not a response')).toBeVisible();

  await page.getByRole('button', { name: 'Record contact attempt' }).click();
  const contact = page.getByRole('dialog');
  await contact.getByLabel('Channel', { exact: true }).selectOption('PHONE');
  await contact.getByLabel('Target Email / Phone / Address').fill(originalProfile.phone);
  await contact.getByLabel('Contact evidence').fill('Synthetic QA phone conversation; asked the fictional client to provide their own original evidence.');
  await contact.getByRole('button', { name: 'Dispatch & Record Attempt' }).click();
  await expect(contact).toHaveCount(0);
  const contacted = await record(page, clientId, '/kyc');
  expect(contacted.contactAttempts.length).toBe(1);
  expect(contacted.contactAttempts[0].clientResponded).toBeFalsy();
  expect(contacted.isDeadlineAnchored).toBe(true);
  await expect(page.getByText('A sent message is not a response')).toBeVisible();
  await page.getByRole('button', { name: 'Complete review', exact: true }).click();
  const completion = page.getByRole('dialog');
  await completion.getByLabel(/^Final Review/).fill('Synthetic completion attempt must be rejected because no actual response is recorded.');
  const rejectedCompletion = page.waitForResponse(r => r.url().endsWith('/kyc/complete') && r.request().method() === 'PUT');
  await completion.getByRole('button', { name: 'Formalize Completion' }).click();
  expect((await rejectedCompletion).status()).toBe(422);
  await expect(completion.getByText('Delivery or acceptance is not an actual client response.')).toBeVisible();
  await screenshot(page, 'contact-does-not-complete-review');
  page.once('dialog', dialog => dialog.accept());
  await completion.getByRole('button', { name: 'Cancel', exact: true }).click();
  await page.getByRole('button', { name: 'Place on HOLD' }).click();
  await page.getByLabel('Hold Reason (Mandatory)').fill('Synthetic QA awaiting required originals.');
  await page.getByRole('button', { name: 'Confirm Hold' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('button', { name: 'Complete review', exact: true })).toBeDisabled();
  expect((await record(page, clientId, '/kyc')).responseDeadlineDate).toBe(contacted.responseDeadlineDate);
  await page.getByRole('button', { name: 'Resolve HOLD', exact: true }).click();
  await page.getByLabel('Reasoned Determination for Clearing HOLD (Mandatory)').fill('Synthetic review can continue; missing evidence remains a separate completion guard.');
  await page.getByRole('button', { name: 'Resolve & Reopen Review' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect((await record(page, clientId, '/kyc')).responseDeadlineDate).toBe(contacted.responseDeadlineDate);
  await page.getByRole('button', { name: 'Record client response' }).click();
  const responseDialog = page.getByRole('dialog');
  await responseDialog.getByLabel('Related contact attempt').selectOption(contacted.contactAttempts[0].id);
  await responseDialog.getByLabel('Response Evidence Notes (Mandatory)').fill('Synthetic client explicitly responded to the recorded phone request; originals remain outstanding.');
  await responseDialog.getByRole('button', { name: 'Save Response Evidence' }).click();
  await expect(responseDialog).toHaveCount(0);
  await expect(page.locator('.review-milestone').filter({ hasText: 'Actual client response' }).getByText('Response evidence recorded')).toBeVisible();
  await page.getByRole('button', { name: 'Complete review', exact: true }).click();
  await page.getByRole('dialog').getByLabel(/^Final Review/).fill('Synthetic response is recorded but missing approved evidence must still prevent completion.');
  const evidenceGuard = page.waitForResponse(r => r.url().endsWith('/kyc/complete') && r.request().method() === 'PUT');
  await page.getByRole('button', { name: 'Formalize Completion' }).click();
  expect((await evidenceGuard).status()).toBe(422);
  await expect(page.getByRole('dialog').getByText('Approve onboarding evidence before KYC completion.')).toBeVisible();
  expect((await record(page, clientId, '/kyc')).reviewStatus).not.toBe('COMPLETED');
  await screenshot(page, 'response-without-approved-evidence-remains-incomplete');
});
