import { test, expect, type Page } from '@playwright/test';
import { createHmac, createHash } from 'node:crypto';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { resolve, join } from 'node:path';

// Genuine local HTTP integration using published synthetic fixtures only.
// Every write is a browser command against a newly created QA client.
const output = resolve('output/playwright/evidence-completion');
const documents = resolve('../Scrooge-CRM-Demo-Pack/01-client-documents/CL-2026-0204-Amelia-Tan');
mkdirSync(output, { recursive: true });
test.use({ actionTimeout: 15_000 });
const digest = (path: string) => createHash('sha256').update(readFileSync(path)).digest('hex');
function code() {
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
    await page.getByLabel('Authenticator code').fill(code());
    const response = page.waitForResponse(r => r.url().endsWith('/auth/login/verify') && r.request().method() === 'POST');
    await page.getByRole('button', { name: 'Verify and sign in' }).click();
    const result = await response;
    if (result.ok()) break;
    expect(result.status(), 'Only a consumed authenticator step permits a retry; the genuine backend must be available.').toBe(401);
    await page.waitForTimeout(30_050 - Date.now() % 30_000);
  }
  await expect(page.locator('#workspace-main')).toBeVisible();
}
async function record(page: Page, id: string, suffix = '') {
  const response = await page.request.get(`/api/v1/clients/${id}${suffix}`);
  expect(response.ok()).toBe(true);
  return response.json();
}
async function go(page: Page, id: string, tab: string) {
  await page.goto(`/#client/${id}/${tab}`);
  await expect(page.locator('#workspace-main')).toBeVisible();
  await expect(page.locator('[aria-busy=true]')).toHaveCount(0);
}
async function capture(page: Page, name: string) {
  await page.screenshot({ path: join(output, `${name}.png`), fullPage: true });
}

test('human-reviewed exact originals approve evidence before a separately confirmed KYC cycle can complete', async ({ page }) => {
  test.setTimeout(300_000);
  await signIn(page);
  await page.goto('/#clients');
  await page.getByRole('button', { name: 'Add client', exact: true }).click();
  const create = page.getByRole('dialog');
  const stamp = Date.now();
  // Names/address match the inspected, published specimen; email/phone identify
  // this independent QA client and are absent from these originals.
  await create.getByLabel(/^First Name/).fill('Amelia');
  await create.getByLabel(/^Last Name/).fill('Tan');
  await create.getByLabel(/^Date of Birth/).fill('1990-04-15');
  await create.getByLabel('Gender', { exact: true }).selectOption('Female');
  await create.getByLabel('Email address').fill(`completion.${stamp}@synthetic.example`);
  await create.getByLabel(/^Mobile Number/).fill('+65' + String(stamp).slice(-8));
  await create.getByLabel(/^Residential Address/).fill('24 Demo Crescent');
  await create.getByLabel(/^Postal Code/).fill('018888');
  await create.getByLabel('State / region').fill('Singapore');
  await create.getByRole('button', { name: 'Save & Open Client 360' }).click();
  await expect(create).toHaveCount(0);
  const clientId = new URL(page.url()).hash.split('/')[1];
  expect(clientId).toBeTruthy();
  await page.getByRole('button', { name: 'Verify identity', exact: true }).click();
  await page.getByLabel('Verification Notes & Evidence Reference (Mandatory)').fill('Inspected the published synthetic passport and address specimen for isolated QA; verification is a separate explicit command.');
  await page.getByRole('button', { name: 'Confirm Verification' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);

  await go(page, clientId, 'evidence');
  await expect(page.getByRole('heading', { name: 'Evidence & onboarding', exact: true })).toBeVisible();
  await page.getByLabel(/^Source of funds/).fill('Synthetic personal savings used for this fictional relationship.');
  await page.getByLabel(/^Source of wealth/).fill('Synthetic accumulated savings declared for this specimen review.');
  await page.getByLabel(/^Declared residential address/).fill('24 Demo Crescent');
  await page.getByLabel(/^Declaration review notes/).fill('Reviewed fictional applicant declaration and published passport/address originals. This tests the default two-document checklist without category-specific wealth claims.');
  await page.getByRole('button', { name: 'Save declarations' }).click();
  await expect(page.getByText('Declarations and category-specific checklist recorded for review.')).toBeVisible();
  const files = [['PASSPORT', '01-passport.png'], ['PROOF_OF_ADDRESS', '02-proof-of-address.png']];
  for (const [index, [category, name]] of files.entries()) {
    await page.getByRole('button', { name: 'Upload document', exact: true }).click();
    const upload = page.getByRole('dialog');
    await upload.getByLabel('Select document').setInputFiles(join(documents, name));
    await upload.getByLabel(`Document category for ${name}`).selectOption(category);
    await upload.getByRole('button', { name: 'Upload document', exact: true }).click();
    await expect(upload).toHaveCount(0);
    await expect.poll(async () => {
      const review = await record(page, clientId, '/onboarding');
      return review.activeOcrJobs.filter((job: any) => job.status === 'COMPLETED').length;
    }, { timeout: 90_000, intervals: [1000, 2000] }).toBe(index + 1);
    await page.getByRole('button', { name: 'Refresh review' }).click();
    await expect(page.locator('[aria-busy=true]')).toHaveCount(0);
  }
  const review = await record(page, clientId, '/onboarding');
  expect(review.evidenceChecklist.every((item: any) => !item.isMandatory || item.isSatisfied)).toBe(true);
  expect(review.activeOcrJobs.length).toBe(2);
  const candidates = review.activeOcrJobs.flatMap((job: any) => job.extractions);
  expect(candidates.length).toBeGreaterThan(0);
  const sourceFiles = new Map(files.map(([, name]) => [digest(join(documents, name)), name]));
  for (const job of review.activeOcrJobs) {
    const fileName = sourceFiles.get(job.sourceSha256);
    expect(fileName).toBeTruthy();
    const group = page.locator('.review-document-group').filter({ hasText: job.evidenceId });
    await group.getByRole('button', { name: 'Inspect original', exact: true }).click();
    const downloadPromise = page.waitForEvent('download', { timeout: 15_000 });
    await page.getByRole('link', { name: 'Open original in a new tab' }).click();
    const downloaded = await downloadPromise;
    const savedPath = join(output, `inspected-${fileName}`);
    await downloaded.saveAs(savedPath);
    expect(digest(savedPath)).toBe(job.sourceSha256);
    await page.getByRole('dialog').getByRole('button', { name: 'Close', exact: true }).click();
  }
  // Human-reviewed expected values come from the inspected specimens, never
  // from a generated proposal. Unknown fields are explicitly rejected.
  const inspected: Record<string, string> = {
    firstName: 'Amelia', lastName: 'Tan', fullName: 'Amelia Tan',
    dateOfBirth: '1990-04-15', documentNumber: 'DEMO-0204',
    issueDate: '2025-01-01', expiryDate: '2030-12-31',
    address: '24 Demo Crescent', city: 'Singapore', state: 'Singapore',
    postalCode: '018888', country: 'Singapore',
  };
  const dispositions: Record<string, string> = {};
  for (const candidate of candidates) {
    expect(candidate.candidateId && candidate.sourceSha256 && candidate.sourceVersion).toBeTruthy();
    // The bounded mapper calls an address bill's bill date "issueDate";
    // keep it bound to this original instead of applying the passport date.
    const expected = candidate.documentType === 'PROOF_OF_ADDRESS' && candidate.fieldKey === 'issueDate'
      ? '2026-10-01' : inspected[candidate.fieldKey];
    const equal = expected && candidate.extractedValue.trim().toLowerCase() === expected.toLowerCase() && !candidate.parseIssue;
    const disposition = !expected ? 'REJECTED' : equal ? 'APPROVED' : 'OVERRIDDEN';
    dispositions[candidate.candidateId] = disposition;
    await page.getByLabel(`Disposition for ${candidate.fieldLabel} ${candidate.candidateId}`, { exact: true }).selectOption(disposition);
    if (disposition === 'OVERRIDDEN') await page.getByLabel(`Corrected value for ${candidate.fieldLabel} ${candidate.candidateId}`, { exact: true }).fill(expected);
    await page.getByLabel(`Decision reason for ${candidate.fieldLabel} ${candidate.candidateId}`, { exact: true }).fill(expected
      ? `Inspected this exact synthetic original and confirmed ${candidate.fieldKey} as ${expected}; correction applied if recognition differed.`
      : 'Inspected the exact synthetic original; this candidate has no reviewed reference value for this bounded QA declaration, so reject it.');
  }
  // Draft selections must still leave the saved candidates pending.
  expect((await record(page, clientId, '/onboarding')).activeOcrJobs.flatMap((job: any) => job.extractions).every((candidate: any) => candidate.disposition === 'PENDING_REVIEW')).toBe(true);
  for (const candidate of candidates) {
    await expect(page.getByLabel(`Disposition for ${candidate.fieldLabel} ${candidate.candidateId}`, { exact: true })).toHaveValue(dispositions[candidate.candidateId]);
  }
  await expect(page.locator('.review-count').filter({ hasText: `${candidates.length} pending` })).toContainText(`${candidates.length} draft`);
  const decisionNotes = 'Inspected both exact synthetic originals, resolved every bound candidate with individual reasons, corrected recognition against the specimen, and reviewed declarations/checklist before explicit approval.';
  await page.getByLabel('Decision notes', { exact: true }).fill(decisionNotes);
  // Refresh uses the same fetchReview path as terminal-job polling. It must
  // refresh authoritative evidence without discarding human work in progress.
  const refresh = page.waitForResponse(r => r.url().endsWith('/onboarding') && r.request().method() === 'GET');
  await page.getByRole('button', { name: 'Refresh review', exact: true }).click();
  const refreshed = await refresh;
  expect(refreshed.ok()).toBe(true);
  await refreshed.finished();
  await expect(page.getByRole('button', { name: 'Refresh review', exact: true })).toBeEnabled();
  for (const candidate of candidates) {
    await expect(page.getByLabel(`Disposition for ${candidate.fieldLabel} ${candidate.candidateId}`, { exact: true })).toHaveValue(dispositions[candidate.candidateId]);
  }
  await expect(page.getByLabel('Decision notes', { exact: true })).toHaveValue(decisionNotes);
  await expect(page.locator('.review-count').filter({ hasText: `${candidates.length} pending` })).toContainText(`${candidates.length} draft`);
  await capture(page, 'all-human-decisions-before-approval');
  const approval = page.waitForResponse(r => r.url().endsWith('/onboarding/decision') && r.request().method() === 'PUT');
  await page.getByRole('button', { name: 'Approve evidence review' }).click();
  const approvalResponse = await approval;
  expect(approvalResponse.ok(), JSON.stringify(await approvalResponse.json())).toBe(true);
  await expect(page.getByRole('heading', { name: /Review cycle .* is closed/ })).toBeVisible();
  const approved = await record(page, clientId, '/onboarding');
  expect(approved.status).toBe('APPROVED');
  expect(approved.activeOcrJobs.flatMap((job: any) => job.extractions).every((candidate: any) => candidate.disposition === dispositions[candidate.candidateId] && candidate.reviewedBy && candidate.decisionReason)).toBe(true);
  const header = page.locator('.client-context-card');
  const approvedClient = await record(page, clientId);
  await expect(header.getByText(`v${approvedClient.version}`, { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Upload document', exact: true })).toBeDisabled();
  await capture(page, 'approved-closed-evidence-cycle');

  await go(page, clientId, 'kyc');
  await expect(page.getByRole('heading', { name: 'Risk & KYC review' })).toBeVisible();
  for (const label of ['PEP indicator', 'High-risk geography', 'Complex ownership structure', 'Multiple / complex wealth sources', 'Material unresolved wealth discrepancy', 'Missing important evidence']) {
    await page.getByLabel(label, { exact: true }).selectOption('false');
  }
  await page.getByLabel('Factor evidence notes').fill('Synthetic Agent determination after current profile verification, individually reviewed candidates and approved default evidence checklist. No unresolved discrepancy is retained in this bounded specimen case.');
  await page.getByRole('button', { name: 'Save reviewed factors' }).click();
  await expect(page.getByText('Agent factor determinations saved; risk remains a proposal until confirmed.')).toBeVisible();
  expect((await record(page, clientId, '/kyc')).riskAssessment.isConfirmedByStaff).toBe(false);
  await page.getByRole('button', { name: 'Confirm risk classification' }).click();
  await page.getByLabel('Mandatory Confirmation / Override Justification').fill('Reviewed six current synthetic factor determinations and approved exact-original evidence; explicitly accept the prototype policy suggestion.');
  await page.getByRole('button', { name: 'Confirm Risk Band' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  const confirmedClient = await record(page, clientId);
  expect(confirmedClient.riskBand).toBe('LOW');
  await expect(header.getByText('Risk: LOW', { exact: true })).toBeVisible();
  await expect(header.getByText('Risk: awaiting review', { exact: true })).toHaveCount(0);
  await expect(header.getByText(`v${confirmedClient.version}`, { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Record contact attempt' }).click();
  const contact = page.getByRole('dialog');
  await contact.getByLabel('Channel', { exact: true }).selectOption('PHONE');
  await contact.getByLabel('Target Email / Phone / Address').fill((await record(page, clientId)).phone);
  await contact.getByLabel('Contact evidence').fill('Synthetic QA phone call completed; requested confirmation of the reviewed fictional declaration.');
  await contact.getByRole('button', { name: 'Dispatch & Record Attempt' }).click();
  await expect(contact).toHaveCount(0);
  const contacted = await record(page, clientId, '/kyc');
  expect(contacted.contactAttempts[0].clientResponded).toBeFalsy();
  await page.getByRole('button', { name: 'Record client response' }).click();
  await page.getByLabel('Related contact attempt').selectOption(contacted.contactAttempts[0].id);
  await page.getByLabel('Response Evidence Notes (Mandatory)').fill('Synthetic client explicitly responded to the recorded phone call and confirmed the reviewed specimen declaration.');
  await page.getByRole('button', { name: 'Save Response Evidence' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  const ready = await record(page, clientId, '/kyc');
  expect(ready.riskAssessment.isConfirmedByStaff).toBe(true);
  expect(ready.contactAttempts.some((attempt: any) => attempt.clientResponded)).toBe(true);
  expect(ready.isOnHold).toBe(false);
  expect((await record(page, clientId)).verificationStatus).toBe('VERIFIED');
  expect((await record(page, clientId, '/onboarding')).status).toBe('APPROVED');
  await page.getByRole('button', { name: 'Complete review', exact: true }).click();
  await page.getByRole('dialog').getByLabel(/^Final Review/).fill('Completed the bounded synthetic KYC cycle after verified profile, approved original evidence, individually resolved candidates, current confirmed risk and actual response.');
  const completion = page.waitForResponse(r => r.url().endsWith('/kyc/complete') && r.request().method() === 'PUT');
  await page.getByRole('button', { name: 'Formalize Completion' }).click();
  const completionResponse = await completion;
  expect(completionResponse.ok(), JSON.stringify(await completionResponse.json())).toBe(true);
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByText('Saved completion in history')).toBeVisible();
  const completed = await record(page, clientId, '/kyc');
  expect(completed.reviewStatus).toBe('COMPLETED');
  expect(completed.completionHistory.length).toBe(1);
  expect(completed.completionHistory[0].confirmedRiskBand).toBe(completed.riskAssessment.confirmedBand);
  await expect(header.getByText(`v${(await record(page, clientId)).version}`, { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Complete review', exact: true })).toBeDisabled();
  await capture(page, 'completed-kyc-with-saved-history');
  writeFileSync(join(output, 'bounded-result.json'), JSON.stringify({
    documentCount: approved.activeOcrJobs.length, candidateCount: candidates.length,
    dispositions: Object.values(dispositions).reduce<Record<string, number>>((counts, value) => ({ ...counts, [value]: (counts[value] || 0) + 1 }), {}),
    onboardingStatus: approved.status, kycStatus: completed.reviewStatus,
    completionHistoryCount: completed.completionHistory.length,
    confirmedRiskBand: completed.riskAssessment.confirmedBand,
  }, null, 2));
});
