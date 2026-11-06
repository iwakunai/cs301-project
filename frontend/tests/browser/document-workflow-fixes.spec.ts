import { test, expect } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import { selectionError, DIRECT_FILE_LIMIT } from '../../src/components/files/fileRules';

test.describe('Document workflow defect fixes (DOC-01 to DOC-08)', () => {
  const screenshotDir = 'output/playwright/document-workflow-fixes';
  mkdirSync(screenshotDir, { recursive: true });

  test('DOC-01: State / Region is exposed and editable in both create client and overview edit modals', async ({ page }) => {
    await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
      user: { id: 'fixture-session-user', name: 'Keane Agent', email: 'keane@scroogebank.internal', role: 'AGENT', status: 'ACTIVE', version: 1 },
      expiresAt: Date.now() + 3_600_000, capabilities: { demoTools: false },
    } }));

    // Test Overview Edit mode
    await page.goto('/tests/fixtures/client-cleanup.html');
    await expect(page.getByText('Lim, Daniel', { exact: true }).first()).toBeVisible();

    // Click Edit profile
    await page.getByRole('button', { name: 'Edit profile', exact: true }).click();
    const stateInput = page.getByLabel('State / Region');
    await expect(stateInput).toBeVisible();
    await expect(stateInput).toHaveValue('Central');

    // Update state to Singapore and save
    await stateInput.fill('Singapore');
    await page.screenshot({ path: `${screenshotDir}/01-doc01-edit-profile-state.png`, fullPage: true });
    await page.getByRole('button', { name: /save changes/i }).click();
    await expect(page.getByText('Singapore, Singapore, Singapore 018953')).toBeVisible();
    await page.screenshot({ path: `${screenshotDir}/02-doc01-saved-profile-state.png`, fullPage: true });

    // Test ClientList Create Modal
    await page.goto('/tests/fixtures/client-cleanup.html?list');
    await page.getByRole('button', { name: 'Add client', exact: true }).click();
    const createDialog = page.getByRole('dialog', { name: 'Start a client relationship' });
    await expect(createDialog).toBeVisible();
    const createStateInput = createDialog.getByLabel('State / Region');
    await expect(createStateInput).toBeVisible();
    await expect(createStateInput).toHaveValue('Singapore');
    await page.screenshot({ path: `${screenshotDir}/03-doc01-create-modal-state.png`, fullPage: true });
  });

  test('DOC-03: exact bytes and explicit exceeds-limit message near 20 MiB boundary', async () => {
    // 20 MiB + 1 byte
    const fakeFile = { size: DIRECT_FILE_LIMIT + 1, name: 'oversized.pdf' } as File;
    const msg = selectionError(fakeFile, 'documents');
    expect(msg).toContain('which exceeds the limit of 20.0 MiB (20,971,520 bytes)');
    expect(msg).toContain('20,971,521 bytes');
  });

  test('DOC-04, DOC-05, DOC-07, DOC-08: Evidence review processing transparency, candidate geometry collapse, history drawer and failure recovery', async ({ page }) => {
    await page.route('**/api/v1/auth/session', route => route.fulfill({ json: {
      user: { id: 'fixture-session-user', name: 'Keane Agent', email: 'keane@scroogebank.internal', role: 'AGENT', status: 'ACTIVE', version: 1 },
      expiresAt: Date.now() + 3_600_000, capabilities: { demoTools: false },
    } }));

    await page.goto('/tests/fixtures/evidence-review-fixes.html');
    await expect(page.getByRole('heading', { name: 'Evidence Review Fixes Fixture' })).toBeVisible();

    // DOC-08: Queue transparency vs running status
    const queuedJob = page.locator('.review-job').filter({ hasText: 'utility-bill.pdf' });
    await expect(queuedJob.getByText('QUEUED', { exact: true })).toBeVisible();
    await expect(queuedJob).toContainText('Queued — waiting for worker capacity (cap of 2 concurrent Textract jobs)');
    await expect(queuedJob).toContainText('Queued at');

    const completedJob = page.locator('.review-job').filter({ hasText: 'singapore-passport.png' });
    await expect(completedJob.getByText('COMPLETED', { exact: true })).toBeVisible();
    await expect(completedJob).toContainText('Completed at');

    // DOC-04: Clear failure recovery guidance and navigation
    const failedJob = page.locator('.review-job').filter({ hasText: 'corrupt-document.png' });
    await expect(failedJob.getByText('FAILED', { exact: true })).toBeVisible();
    await expect(failedJob).toContainText('Document processing failed');
    await expect(failedJob).toContainText('In-place reprocessing of corrupted or unsupported files is not supported');
    await expect(failedJob).toContainText('reject this cycle or request additional evidence below');
    const navBtn = failedJob.getByRole('button', { name: 'Go to review decision ↓' });
    await expect(navBtn).toBeVisible();
    await page.screenshot({ path: `${screenshotDir}/04-doc08-doc04-queue-and-failure.png`, fullPage: true });

    // DOC-05: Coordinate clutter collapsed behind expandable summary
    const candMain = page.locator('.review-candidate').filter({ hasText: 'First name' });
    // Header shows clean page info
    await expect(candMain.getByText('Page 1', { exact: true })).toBeVisible();
    // Raw coordinates dict is collapsed inside details summary
    const geoDetails = candMain.locator('details').filter({ hasText: 'Source geometry & coordinates' });
    await expect(geoDetails).toBeVisible();
    await expect(geoDetails.locator('pre')).toContainText('0.1234567');

    // Completed decisions are grouped
    await expect(page.getByText('Completed candidate decisions (1)')).toBeVisible();
    await page.screenshot({ path: `${screenshotDir}/05-doc05-coordinates-and-grouping.png`, fullPage: true });

    // DOC-07: Previous review cycles read-only history
    const historySection = page.locator('section').filter({ hasText: 'Previous Review Cycles (History)' });
    await expect(historySection).toBeVisible();
    const cycle1Drawer = historySection.locator('details').filter({ hasText: 'Cycle 1 History' });
    await expect(cycle1Drawer).toBeVisible();
    await cycle1Drawer.click();

    // Verify decisions and historical original lineage
    await expect(cycle1Drawer).toContainText('Cycle 1 approved all submitted evidence.');
    await expect(cycle1Drawer).toContainText('Reopened to update client residential proof.');
    await expect(cycle1Drawer).toContainText('c1-passport-specimen.png');
    await expect(cycle1Drawer).toContainText('SHA: e3b0c44298fc…');
    await expect(cycle1Drawer).toContainText('11 extractions');
    await page.screenshot({ path: `${screenshotDir}/06-doc07-history-drawer-expanded.png`, fullPage: true });

    // Test Inspect original button for historical document
    await cycle1Drawer.getByRole('button', { name: 'Inspect original' }).click();
    await expect(page.getByRole('dialog', { name: 'Inspect the original document' })).toBeVisible();
    await expect(page.getByText('Inspected: ev-c1-pass-original')).toBeVisible();
    await page.screenshot({ path: `${screenshotDir}/07-doc07-inspect-original-modal.png`, fullPage: true });
  });

});
