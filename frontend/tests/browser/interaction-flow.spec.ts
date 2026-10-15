import { test, expect, type Page } from '@playwright/test';
import { createHmac } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';
import AxeBuilder from '@axe-core/playwright';

// Only the repository's published synthetic local fixture is used.
const clientId = 'CL-2026-0204';
const base = `/api/v1/clients/${clientId}`;
const output = 'output/playwright/interaction-qa';
mkdirSync(output, { recursive: true });
function totp() {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits = [...'JBSWY3DPEHPK3PXP'].map(value => alphabet.indexOf(value).toString(2).padStart(5, '0')).join('');
  const key = Buffer.from(bits.match(/.{8}/g)!.map(value => parseInt(value, 2)));
  const counter = Buffer.alloc(8); counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000)));
  const hash = createHmac('sha1', key).update(counter).digest();
  return String((hash.readUInt32BE(hash.at(-1)! & 15) & 0x7fffffff) % 1_000_000).padStart(6, '0');
}
async function signIn(page: Page) {
  await page.goto('/');
  await page.getByLabel('Staff email').fill('sarah.jenkins@staff.scroogebank.internal');
  await page.getByLabel('Password', { exact: true }).fill('LocalOnly!301');
  for (let attempt = 0; attempt < 4; attempt++) {
    await page.getByLabel('Authenticator code').fill(totp());
    const response = page.waitForResponse(value => value.url().endsWith('/auth/login') && value.request().method() === 'POST');
    await page.getByRole('button', { name: 'Sign in securely' }).click();
    const result = await response;
    if (result.ok()) break;
    expect([401, 429], 'Respect genuine replay rejection and server login throttling').toContain(result.status());
    if (attempt < 3) await page.waitForTimeout(result.status() === 429 ? 61_000 : 30_050 - Date.now() % 30_000);
  }
  await expect(page.locator('#workspace-main')).toBeVisible();
}
async function route(page: Page, tab: string) {
  await page.goto(`/#client/${clientId}/${tab}`);
  await expect(page.locator('#workspace-main')).toBeVisible();
  await expect(page.locator('[aria-busy=true]')).toHaveCount(0);
}
async function savedRows(page: Page, endpoint: string): Promise<any[]> {
  const response = await page.request.get(base + endpoint);
  expect(response.ok()).toBe(true);
  return response.json();
}
async function screenshot(page: Page, filename: string) {
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({ path: join(output, filename), fullPage: true });
}
async function captureNote(page: Page, title: string, text: string) {
  await route(page, 'interactions');
  await page.getByRole('button', { name: 'Write a note', exact: true }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByLabel('Interaction Title').fill(title);
  await dialog.getByLabel('Interaction Notes & Summary').fill(text);
  const saved = page.waitForResponse(response => response.url().endsWith('/interaction-sources') && response.request().method() === 'POST');
  await dialog.getByRole('button', { name: 'Save note for review' }).click();
  expect((await saved).ok()).toBe(true);
  await expect(dialog).toHaveCount(0);
  await page.getByLabel('Search interaction sources').fill(title);
  await expect(page.getByRole('heading', { name: title, exact: true })).toBeVisible();
  return (await savedRows(page, '/interaction-sources')).find(row => row.title === title);
}

test('captured sources require approval; task edits, conflicts and lifecycle persist', async ({ page, context }) => {
  const errors: string[] = []; page.on('pageerror', error => errors.push(error.message));
  await signIn(page);
  const stamp = Date.now(); const title = `Manual QA source ${stamp}`;
  const tasksBefore = await savedRows(page, '/tasks');
  const source = await captureNote(page, title, 'Synthetic client discussed their account service. Agent will review the saved source before recording an approved relationship summary.');
  expect(source.aiStatus).toBe('NONE');
  expect((await savedRows(page, '/approved-interactions')).some(row => row.sourceId === source.id)).toBe(false);
  const card = page.locator('article').filter({ has: page.getByRole('heading', { name: title, exact: true }) });
  await card.getByRole('button', { name: 'Review manually' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByText('Compare with the saved source', { exact: true }).click();
  await expect(dialog.locator('details p')).toHaveText(source.rawContent);
  const summary = `Reviewed synthetic relationship note ${stamp}; no client profile update or follow-up task was authorized.`;
  await dialog.getByLabel('Approved summary').fill(summary);
  await dialog.getByRole('button', { name: 'Approve summary', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  const approved = (await savedRows(page, '/approved-interactions')).find(row => row.sourceId === source.id);
  expect(approved.summary).toBe(summary);
  expect((await savedRows(page, '/tasks')).map(row => row.id)).toEqual(tasksBefore.map(row => row.id));
  await page.getByRole('button', { name: /Approved timeline/ }).click();
  await expect(page.getByText(summary, { exact: true })).toBeVisible();
  await screenshot(page, 'manual-approved.png');

  await route(page, 'tasks');
  const taskTitle = `QA task lifecycle ${stamp}`;
  await page.getByRole('button', { name: 'Create task', exact: true }).click();
  await page.getByRole('dialog').getByLabel('Task Title', { exact: true }).fill(taskTitle);
  await page.getByRole('dialog').getByLabel('Task Description').fill('Synthetic staff commitment; no message will be sent to a client.');
  await page.getByRole('dialog').getByLabel('Priority', { exact: true }).selectOption('HIGH');
  await page.getByRole('dialog').getByLabel('Due Date').fill('2026-12-15');
  await page.getByRole('dialog').getByRole('button', { name: 'Save Task' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await page.getByLabel('Search follow-up tasks').fill(taskTitle);
  const taskCard = page.getByRole('article', { name: `Task: ${taskTitle}`, exact: true });
  await expect(taskCard).toBeVisible();
  const taskId = (await savedRows(page, '/tasks')).find(row => row.title === taskTitle).id;
  const readTask = async () => (await savedRows(page, '/tasks')).find(row => row.id === taskId);
  expect((await readTask()).status).toBe('PENDING');
  expect((await readTask()).inAppReminderEnabled).toBe(true);

  // Two genuine browser tabs load the same version, then one saves first.
  const stale = await context.newPage();
  await route(stale, 'tasks');
  await stale.getByLabel('Search follow-up tasks').fill(taskTitle);
  await stale.getByRole('article', { name: `Task: ${taskTitle}`, exact: true }).getByRole('button', { name: 'Edit', exact: true }).click();
  await stale.getByRole('dialog').getByLabel('Task Description').fill('Stale edit that must not overwrite the current task.');
  await taskCard.getByRole('button', { name: 'Edit', exact: true }).click();
  await page.getByRole('dialog').getByLabel('Task Description').fill('Reviewed current description retained after a rejected stale edit.');
  await page.getByRole('dialog').getByLabel('Due Date').fill('2026-12-16');
  await page.getByRole('dialog').getByRole('button', { name: 'Save Task' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  const conflict = stale.waitForResponse(response => response.url().endsWith(`/tasks/${taskId}`) && response.request().method() === 'PATCH');
  await stale.getByRole('dialog').getByRole('button', { name: 'Save Task' }).click();
  expect((await conflict).status()).toBe(409);
  await expect(stale.getByRole('dialog').getByRole('alert')).toContainText('record changed');
  await expect(stale.getByRole('dialog').getByLabel('Task Description')).toHaveValue('Stale edit that must not overwrite the current task.');
  expect((await readTask()).description).toBe('Reviewed current description retained after a rejected stale edit.');
  expect((await readTask()).dueDate).toBe('2026-12-16');
  await screenshot(stale, 'task-version-conflict.png');
  await stale.close();

  await taskCard.getByRole('button', { name: 'Start task' }).click();
  await expect(taskCard.getByText('IN PROGRESS', { exact: true })).toBeVisible();
  expect((await readTask()).status).toBe('IN_PROGRESS');
  await taskCard.getByRole('button', { name: 'Complete', exact: true }).click();
  await expect(taskCard).toHaveCount(0);
  expect((await readTask()).status).toBe('COMPLETED');
  expect((await readTask()).inAppReminderEnabled).toBe(false);
  await page.getByLabel('Show completed & dismissed').check();
  await expect(taskCard.getByText('COMPLETED', { exact: true })).toBeVisible();
  await taskCard.getByRole('button', { name: 'Restore task' }).click();
  await expect(taskCard.getByRole('button', { name: 'Start task' })).toBeVisible();
  expect((await readTask()).status).toBe('PENDING');
  expect((await readTask()).inAppReminderEnabled).toBe(false);
  await taskCard.getByRole('button', { name: 'Edit', exact: true }).click();
  await page.getByRole('dialog').getByLabel('Enable in-app staff workspace reminder').check();
  await page.getByRole('dialog').getByRole('button', { name: 'Save Task' }).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  expect((await readTask()).inAppReminderEnabled).toBe(true);
  await taskCard.getByRole('button', { name: 'Dismiss task' }).click();
  await expect(taskCard.getByText('DISMISSED', { exact: true })).toBeVisible();
  expect((await readTask()).status).toBe('CANCELLED');
  expect((await readTask()).inAppReminderEnabled).toBe(false);
  await page.reload();
  await page.getByLabel('Show completed & dismissed').check();
  await page.getByLabel('Search follow-up tasks').fill(taskTitle);
  await expect(taskCard).toBeVisible();
  await screenshot(page, 'task-dismissed-history.png');
  await page.setViewportSize({ width: 390, height: 844 });
  await screenshot(page, 'task-dismissed-history-mobile.png');
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(391);
  expect(errors).toEqual([]);
  writeFileSync(join(output, 'manual-task-receipt.json'), JSON.stringify({ completedAt: new Date().toISOString(), sourceId: source.id, approvedInteractionId: approved.id, task: await readTask(), rejectedStaleEditStatus: 409 }, null, 2));
});

test('real worker draft can be reviewed and approved with zero selected tasks', async ({ page }) => {
  await signIn(page);
  const stamp = Date.now(); const title = `AI QA source ${stamp}`;
  const source = await captureNote(page, title, 'Client: I discussed my savings account service today. Agent: I explained how to view the saved statement. No follow-up action or deadline was agreed.');
  const card = page.locator('article').filter({ has: page.getByRole('heading', { name: title, exact: true }) });
  await card.getByRole('button', { name: 'Prepare a draft' }).click();
  const deadline = Date.now() + 170_000;
  let saved = source;
  while (Date.now() < deadline) {
    saved = (await savedRows(page, '/interaction-sources')).find(row => row.id === source.id);
    if (['PROPOSAL_READY', 'FAILED'].includes(saved.aiStatus)) break;
    await page.waitForTimeout(1500);
  }
  writeFileSync(join(output, 'ai-worker-status.json'), JSON.stringify({ capturedAt: new Date().toISOString(), sourceId: source.id, aiStatus: saved.aiStatus, aiError: saved.aiError || null }, null, 2));
  test.skip(saved.aiStatus !== 'PROPOSAL_READY', `Genuine worker draft unavailable: ${saved.aiStatus}; ${saved.aiError || 'bounded local wait expired'}`);
  const review = page.getByRole('region', { name: 'AI proposal review', exact: true });
  if (!await review.isVisible()) await card.getByRole('button', { name: 'Review AI proposal' }).click();
  await expect(review).toBeVisible();
  const proposalResponse = await page.request.get(`${base}/ai-proposals/${saved.aiProposalId}`);
  expect(proposalResponse.ok()).toBe(true);
  const proposal = await proposalResponse.json();
  expect(proposal.provider).toBeTruthy();
  if (proposal.proposedFollowUpTasks.length) {
    await review.getByRole('button', { name: 'Edit draft' }).click();
    while (await review.getByRole('button', { name: /Remove selected task/ }).count()) await review.getByRole('button', { name: /Remove selected task/ }).first().click();
    await review.getByRole('button', { name: 'Save edits' }).click();
    await expect(review.getByRole('button', { name: 'Edit draft' })).toBeVisible();
  }
  await expect(review.getByText('0 selected', { exact: true })).toBeVisible();
  await review.getByLabel('Review comments').fill('Reviewed the synthetic original; no follow-up action or date was agreed. Optional suggestions remain unselected.');
  const taskIdsBefore = (await savedRows(page, '/tasks')).map(row => row.id);
  await screenshot(page, 'real-ai-zero-tasks-review.png');
  await review.getByRole('button', { name: 'Approve summary', exact: true }).click();
  await expect(review).toHaveCount(0);
  expect((await savedRows(page, '/tasks')).map(row => row.id)).toEqual(taskIdsBefore);
  const approved = (await savedRows(page, '/approved-interactions')).find(row => row.sourceId === source.id);
  expect(approved).toBeTruthy();
  writeFileSync(join(output, 'ai-approval-receipt.json'), JSON.stringify({ completedAt: new Date().toISOString(), sourceId: source.id, proposalId: proposal.id, provider: proposal.provider, approvedInteractionId: approved.id, selectedTasks: 0 }, null, 2));
});

// Isolated component checks: no sign-in, live API, uploads, model or business writes.
test.describe('compact review', () => {
  const fixture = '/tests/fixtures/dated-followups.html';
  const review = (page: Page) => page.getByRole('region', {name:'AI proposal review',exact:true});
  const candidates = (page: Page) => review(page).locator('.interaction-compact-task:not(.interaction-compact-task-selected)');

  test('uses the filename, keeps source detail optional and falls back to the source title', async ({page}) => {
    await page.goto(fixture);
    await expect(review(page).getByRole('heading',{name:'synthetic-meeting.webm'})).toBeVisible();
    await expect(review(page).getByRole('heading',{name:'Summary',exact:true})).toBeVisible();
    await expect(review(page).getByText('COMPONENT_FIXTURE',{exact:true})).toBeHidden();
    await expect(review(page).getByRole('button',{name:'Add task',exact:true})).toHaveCount(2);
    await expect(review(page).getByRole('textbox',{name:/Confirmed due date/})).toHaveCount(0);
    await review(page).getByText('Source details',{exact:true}).click();
    await expect(review(page).getByText('COMPONENT_FIXTURE',{exact:true})).toBeVisible();
    await page.goto(fixture+'?no-file');
    await expect(review(page).getByRole('heading',{name:'Synthetic meeting',exact:true})).toBeVisible();
  });

  test('Add task requires confirmation, retains edited dates and selects without approving', async ({page}) => {
    await page.goto(fixture);
    await candidates(page).first().getByRole('button',{name:'Add task',exact:true}).click();
    await expect(page.getByLabel('Confirmed due date 1',{exact:true})).toHaveValue('2026-12-14');
    await page.getByLabel('Confirmed due date 1',{exact:true}).fill('2026-12-16');
    const select = review(page).getByRole('button',{name:'Select task',exact:true});
    await expect(select).toBeDisabled();
    await candidates(page).first().getByRole('checkbox').check();
    await select.click();
    await expect(review(page).locator('.interaction-compact-task-selected')).toHaveCount(1);
    await expect(page.getByRole('status',{name:'Fixture selected drafts'})).toContainText('2026-12-16');
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
    await review(page).getByRole('button',{name:'Edit draft'}).click();
    await page.getByLabel('Proposed task due date 1',{exact:true}).fill('2026-12-18');
    await review(page).getByRole('button',{name:'Cancel edits'}).click();
    await expect(review(page).getByText('Due 2026-12-16',{exact:true})).toBeVisible();
    await candidates(page).first().getByRole('button',{name:'Add task',exact:true}).click();
    await expect(page.getByLabel('Confirmed due date 2',{exact:true})).toHaveValue('2026-12-15');
  });

  test('Dismiss, Undo and Restore preserve the suggestion draft without selecting it', async ({page}) => {
    await page.goto(fixture);
    await candidates(page).first().getByRole('button',{name:'Add task',exact:true}).click();
    await page.getByLabel('Confirmed due date 1',{exact:true}).fill('2026-12-16');
    await candidates(page).first().getByRole('button',{name:/Dismiss suggestion:/}).click();
    await expect(candidates(page)).toHaveCount(1);
    await review(page).getByRole('button',{name:'Undo',exact:true}).click();
    await expect(page.getByLabel('Confirmed due date 1',{exact:true})).toHaveValue('2026-12-16');
    await candidates(page).first().getByRole('button',{name:/Dismiss suggestion:/}).click();
    await review(page).getByRole('button',{name:'Dismissed (1)',exact:true}).click();
    await review(page).getByRole('button',{name:'Restore',exact:true}).click();
    await expect(page.getByRole('status',{name:'Fixture selected drafts'})).toHaveText('Selected drafts: none');
    await expect(page.getByLabel('Confirmed due date 1',{exact:true})).toHaveValue('2026-12-16');
  });

  test('summary-only approval and required review comments retain their guards', async ({page}) => {
    await page.goto(fixture+'?no-tasks');
    await review(page).getByRole('button',{name:'Approve summary',exact:true}).click();
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: APPROVE; calls: 1');
    await page.goto(fixture+'?warnings');
    await expect(review(page).getByText('Unsupported model quotes were omitted.',{exact:true})).toBeHidden();
    await review(page).getByText('Review checks (2)',{exact:true}).click();
    await expect(review(page).getByText('Unsupported model quotes were omitted.',{exact:true})).toBeVisible();
    await review(page).getByRole('button',{name:'Approve summary',exact:true}).click();
    await expect(page.getByLabel('Review comments',{exact:true})).toBeFocused();
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
    await page.getByLabel('Review comments',{exact:true}).fill('Checked the source and excluded unconfirmed suggestions.');
    await review(page).getByRole('button',{name:'Approve summary',exact:true}).click();
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: APPROVE; calls: 1');
  });

  test('summary edits save or cancel correctly; failed task selections retain input', async ({page}) => {
    await page.goto(fixture);
    await review(page).getByRole('button',{name:'Edit draft'}).click();
    const summary = page.getByLabel('Proposed relationship summary');
    await summary.fill('Unsaved edit');
    await review(page).getByRole('button',{name:'Cancel edits'}).click();
    await expect(review(page).getByText('Unsaved edit',{exact:true})).toHaveCount(0);
    await review(page).getByRole('button',{name:'Edit draft'}).click();
    await summary.fill('Reviewed summary');
    await expect(review(page).getByRole('button',{name:'Approve summary',exact:true})).toBeDisabled();
    await review(page).getByRole('button',{name:'Save edits'}).click();
    await expect(review(page).getByText('Reviewed summary',{exact:true})).toBeVisible();
    await page.goto(fixture+'?update-error');
    await candidates(page).first().getByRole('button',{name:'Add task',exact:true}).click();
    await page.getByLabel('Confirmed due date 1',{exact:true}).fill('2026-12-16');
    await candidates(page).first().getByRole('checkbox').check();
    await review(page).getByRole('button',{name:'Select task',exact:true}).click();
    await expect(review(page).getByRole('alert')).toContainText('Draft not saved');
    await expect(page.getByLabel('Confirmed due date 1',{exact:true})).toHaveValue('2026-12-16');
    await expect(page.getByRole('status',{name:'Fixture selected drafts'})).toHaveText('Selected drafts: none');
  });

  test('requesting changes validates comments and version conflicts preserve review input', async ({page}) => {
    await page.goto(fixture);
    await review(page).getByRole('button',{name:'Request changes'}).click();
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
    await page.getByLabel('Review comments',{exact:true}).fill('Confirm the person responsible.');
    await review(page).getByRole('button',{name:'Request changes'}).click();
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: CLARIFY; calls: 1');
    await page.goto(fixture+'?decision-conflict');
    await page.getByLabel('Review comments',{exact:true}).fill('Keep my review notes');
    await review(page).getByRole('button',{name:'Approve summary',exact:true}).click();
    await expect(review(page).getByText('Synthetic version conflict.',{exact:false})).toBeVisible();
    await expect(page.getByLabel('Review comments',{exact:true})).toHaveValue('Keep my review notes');
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: none; calls: 1');
  });

  test('desktop and mobile remain readable with accessible button and editor controls', async ({page}) => {
    mkdirSync('output/playwright/compact-review',{recursive:true});
    for (const [width,height] of [[320,780],[390,844],[768,1024],[1440,1000]]) {
      await page.setViewportSize({width,height});
      await page.goto(fixture+'?warnings');
      expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
      const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();
      expect(result.violations.map(item=>item.id)).toEqual([]);
      await page.screenshot({path:`output/playwright/compact-review/review-${width}.png`,fullPage:true});
      await candidates(page).first().getByRole('button',{name:'Add task',exact:true}).click();
      await expect(page.getByLabel('Confirmed due date 1',{exact:true})).toBeVisible();
      expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
      const editor=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();
      expect(editor.violations.map(item=>item.id)).toEqual([]);
      await page.screenshot({path:`output/playwright/compact-review/editor-${width}.png`,fullPage:true});
    }
  });
});
