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
  await page.getByLabel('Password', { exact: true }).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();
  for (let attempt = 0; attempt < 4; attempt++) {
    await page.getByLabel('Authenticator code').fill(totp());
    const response = page.waitForResponse(value => value.url().endsWith('/auth/login/verify') && value.request().method() === 'POST');
    await page.getByRole('button', { name: 'Verify and sign in' }).click();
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
  expect((await savedRows(page, '/approved-interactions')).some(row => row.title === title)).toBe(false);
  const card = page.locator('article').filter({ has: page.getByRole('heading', { name: title, exact: true }) });
  await card.getByRole('button', { name: 'Write summary' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByText('Compare with the saved source', { exact: true }).click();
  await expect(dialog.locator('details p')).toHaveText(source.rawContent);
  const summary = `Reviewed synthetic relationship note ${stamp}; no client profile update or follow-up task was authorized.`;
  await expect(dialog.getByLabel('Summary', { exact: true })).toHaveValue('');
  await dialog.getByLabel('Summary', { exact: true }).fill(summary);
  await dialog.getByRole('button', { name: 'Approve summary', exact: true }).click();
  await expect(dialog).toHaveCount(0);
  const approved = (await savedRows(page, '/approved-interactions')).find(row => row.title === title && row.summary === summary);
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
  if (!await review.isVisible()) await card.getByRole('button', { name: 'Review draft' }).click();
  await expect(review).toBeVisible();
  const proposalResponse = await page.request.get(`${base}/ai-proposals/${saved.aiProposalId}`);
  expect(proposalResponse.ok()).toBe(true);
  const proposal = await proposalResponse.json();
  expect(proposal.proposedSummary.trim()).toBeTruthy();
  expect(proposal.summaryStatus).not.toBe('UNAVAILABLE');
  if (proposal.proposedFollowUpTasks.length) {
    while (await review.getByRole('article', { name: /^Selected task / }).count()) {
      const row = review.getByRole('article', { name: /^Selected task / }).first();
      await row.locator('.review-task-expand').click();
      await row.getByRole('button', { name: 'Remove', exact: true }).click();
    }
    await review.getByRole('button', { name: 'Save draft' }).click();
    await expect(review.getByRole('button', { name: 'Save draft' })).toBeDisabled();
  }
  await expect(review.getByText('0 selected', { exact: true })).toBeVisible();
  await review.getByRole('button', { name: 'Review & approve', exact: true }).click();
  await page.getByRole('dialog', { name: 'Review summary and tasks' }).getByRole('textbox', { name: /Approval note|How did you resolve/ }).fill('Reviewed the synthetic original; no follow-up action or date was agreed. Optional suggestions remain unselected.');
  const taskIdsBefore = (await savedRows(page, '/tasks')).map(row => row.id);
  await screenshot(page, 'real-ai-zero-tasks-review.png');
  await review.getByRole('button', { name: 'Approve summary', exact: true }).click();
  await expect(review).toHaveCount(0);
  expect((await savedRows(page, '/tasks')).map(row => row.id)).toEqual(taskIdsBefore);
  const approved = (await savedRows(page, '/approved-interactions')).find(row => row.title === title && row.summary === proposal.proposedSummary);
  expect(approved).toBeTruthy();
  writeFileSync(join(output, 'ai-approval-receipt.json'), JSON.stringify({ completedAt: new Date().toISOString(), sourceId: source.id, proposalId: proposal.id, summaryStatus: proposal.summaryStatus, approvedInteractionId: approved.id, selectedTasks: 0 }, null, 2));
});

test.describe('review workspace',()=>{
  const fixture='/tests/fixtures/dated-followups.html';
  const review=(page:Page)=>page.getByRole('region',{name:'AI proposal review',exact:true});
  const suggestion=(page:Page,index=1)=>review(page).getByRole('article',{name:`Suggested task ${index}`,exact:true});
  const reviewDialog=(page:Page)=>page.getByRole('dialog',{name:'Review summary and tasks',exact:true});
  async function openReview(page:Page) {
    if(!await reviewDialog(page).isVisible())await review(page).getByRole('button',{name:'Review & approve',exact:true}).click();
    await expect(reviewDialog(page)).toBeVisible();
    return reviewDialog(page);
  }
  async function showTasks(page:Page) {
    const toggle=review(page).getByRole('button',{name:/^Tasks · \d+ selected$/});
    if(await toggle.isVisible())await toggle.click();
  }
  async function expandTask(row:ReturnType<typeof suggestion>) {
    const toggle=row.locator('.review-task-expand');
    if(await toggle.getAttribute('aria-expanded')!=='true')await toggle.click();
  }
  async function selectTask(page:Page) {
    await showTasks(page);await expandTask(suggestion(page));
    await suggestion(page).getByRole('button',{name:'Add task',exact:true}).click();
    await expect(page.getByLabel('Task due date',{exact:true})).toHaveValue('2026-12-14');
    await page.getByLabel('Task due date',{exact:true}).fill('2026-12-16');
    await expect(page.getByRole('button',{name:'Add to draft',exact:true})).toBeDisabled();
    await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Add to draft',exact:true}).click();
  }
  test('filename fallback, immutable transcript and optional summary',async({page})=>{
    await page.goto(fixture+'?audio');
    await expect(review(page).getByRole('heading',{name:'synthetic-meeting.webm'})).toBeVisible();
    await expect(review(page).locator('.review-transcript-text')).toContainText('[unrecognisable]');
    await expect(review(page).locator('.transcript-unclear')).toHaveText('[unrecognisable]');
    await expect(review(page).locator('[contenteditable=true]')).toHaveCount(0);
    await expect(page.getByRole('dialog')).toHaveCount(0);
    await openReview(page);await expect(reviewDialog(page).getByText('Synthetic UI check:',{exact:false})).toBeVisible();
    await page.goto(fixture+'?no-file');await expect(review(page).getByRole('heading',{name:'Synthetic meeting',exact:true})).toBeVisible();
    await expect(page.getByRole('region',{name:'Recording player'})).toHaveCount(0);
  });
  test('selection is staged, explicitly saved, then approved separately',async({page})=>{
    await page.goto(fixture);await selectTask(page);
    await expect(review(page).getByRole('article',{name:'Selected task 1',exact:true})).toBeVisible();
    await expect(page.getByRole('status',{name:'Fixture saves'})).toHaveText('Saves: 0');
    await openReview(page);await expect(reviewDialog(page).getByRole('button',{name:'Approve summary & 1 task',exact:true})).toBeDisabled();
    await reviewDialog(page).getByRole('button',{name:'Save draft'}).click();
    await expect(page.getByRole('status',{name:'Fixture selected drafts'})).toContainText('2026-12-16');
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
    await review(page).getByRole('button',{name:'Approve summary & 1 task',exact:true}).click();
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: APPROVE; calls: 1');
  });
  test('dismiss undo restore and removing selections use one explicit save',async({page})=>{
    await page.goto(fixture);await expandTask(suggestion(page));await suggestion(page).getByRole('button',{name:'Dismiss',exact:true}).click();
    await expect(suggestion(page)).toHaveCount(0);await review(page).getByRole('button',{name:'Undo',exact:true}).click();
    await expect(suggestion(page)).toBeVisible();await expandTask(suggestion(page));await suggestion(page).getByRole('button',{name:'Dismiss',exact:true}).click();
    await review(page).getByRole('button',{name:'Dismissed (1)',exact:true}).click();await expandTask(suggestion(page));await review(page).getByRole('button',{name:'Restore',exact:true}).click();
    await selectTask(page);const selected=review(page).getByRole('article',{name:'Selected task 1',exact:true});await expandTask(selected);await selected.getByRole('button',{name:'Remove',exact:true}).click();
    await expect(suggestion(page)).toBeVisible();await expect(page.getByRole('status',{name:'Fixture saves'})).toHaveText('Saves: 0');
  });
  test('manual task works without a selection and checks required fields',async({page})=>{
    await page.goto(fixture+'?no-tasks');await review(page).getByRole('button',{name:'Add task manually',exact:true}).click();
    await expect(page.getByLabel('Task title',{exact:true})).toHaveValue('');
    await page.getByLabel('Task title',{exact:true}).fill('Call the client');await page.getByLabel('Task description',{exact:true}).fill('Agent-reviewed manual follow-up');
    await page.getByLabel('Task due date',{exact:true}).fill('2026-12-19');await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Add to draft',exact:true}).click();
    await expect(review(page).getByRole('article',{name:'Selected task 1',exact:true})).toContainText('Call the client');
    await review(page).getByRole('button',{name:'Save draft'}).click();await expect(page.getByRole('status',{name:'Fixture selected drafts'})).toContainText('Call the client');
  });
  test('cross-segment text selection prefills a task without changing the transcript',async({page})=>{
    await page.goto(fixture+'?audio');
    const before=await page.locator('.review-transcript-text').innerText();
    await page.locator('.review-transcript-text').evaluate(root=>{
      const spans=root.querySelectorAll('[data-transcript-offset]');const range=document.createRange();
      range.selectNodeContents(spans[0]);range.setEndAfter(spans[spans.length-1]);const selection=window.getSelection()!;selection.removeAllRanges();selection.addRange(range);document.dispatchEvent(new Event('selectionchange'));
    });
    await review(page).getByRole('button',{name:'Add task from selection',exact:true}).click();
    await expect(page.getByLabel('Task title',{exact:true})).not.toHaveValue('');
    await expect(page.locator('.review-task-editor blockquote')).toContainText('[unrecognisable]');
    expect(await page.locator('.review-transcript-text').innerText()).toBe(before);
  });
  test('keyboard passage selection activates the same add control',async({page})=>{
    await page.goto(fixture+'?audio');const passage=page.locator('[data-block]').first();await passage.focus();await page.keyboard.press('Alt+Enter');
    await review(page).getByRole('button',{name:'Add task from selection',exact:true}).click();
    await expect(page.getByLabel('Task title',{exact:true})).toHaveValue("I'll send you a progress update by Monday, December 14th, 2026.");
  });
  test('real media play, pause, seeking, speed, markers and segment highlighting',async({page})=>{
    await page.goto(fixture+'?audio');const play=page.getByRole('button',{name:'Play recording',exact:true});await expect(play).toBeEnabled();await play.click();
    await expect(page.getByRole('button',{name:'Pause recording',exact:true})).toBeVisible();
    await expect(page.locator('[data-block="segment-0"]')).toHaveClass(/is-playing/);
    await page.getByRole('button',{name:'Pause recording',exact:true}).click();await page.getByRole('button',{name:'Forward 10 seconds'}).click();
    await expect.poll(()=>page.locator('audio').evaluate(node=>(node as HTMLAudioElement).currentTime)).toBeGreaterThan(9);
    await page.getByLabel('Playback speed').selectOption('1.5');expect(await page.locator('audio').evaluate(node=>(node as HTMLAudioElement).playbackRate)).toBe(1.5);
    await suggestion(page,2).getByRole('button',{name:'Show source: ~0:14',exact:true}).click();await expect(page.locator('[data-block="segment-2"]')).toHaveClass(/is-playing/);
    await page.getByLabel('Recording position').press('Home');await expect.poll(()=>page.locator('audio').evaluate(node=>(node as HTMLAudioElement).currentTime)).toBeLessThan(1);
  });
  test('gaps are neutral, not invented unrecognisable speech',async({page})=>{
    await page.goto(fixture+'?audio');await page.getByRole('button',{name:'Review 1 audio gap',exact:true}).click();
    await expect(page.getByRole('button',{name:'No transcript for 0:04–0:12 · Replay',exact:true})).toBeVisible();
    await expect(page.locator('.transcript-unclear')).toHaveCount(1);
  });
  test('missing timing and repeated excerpts never manufacture task timestamps',async({page})=>{
    await page.goto(fixture+'?audio&no-timing');await expect(page.getByText('Transcript timing is unavailable.',{exact:true})).toBeVisible();await expect(page.getByRole('button',{name:'Recording tasks',exact:true})).toHaveCount(0);
    await page.goto(fixture+'?repeated');await expect(suggestion(page).getByRole('button',{name:'Show source: Repeated passage',exact:true})).toBeVisible();
  });
  test('audio errors preserve transcript review and retry controls',async({page})=>{
    await page.goto(fixture+'?audio&audio-error');await expect(page.getByRole('alert')).toContainText('Synthetic original unavailable.');await expect(page.getByRole('button',{name:'Reload audio'})).toBeVisible();
    await expect(page.locator('.review-transcript-text')).toContainText('[unrecognisable]');await expect(page.getByRole('button',{name:'Play recording',exact:true})).toBeDisabled();
  });
  test('required comments, summary-only approval and source conflicts retain guards',async({page})=>{
    await page.goto(fixture+'?warnings&no-tasks');await openReview(page);await reviewDialog(page).getByRole('button',{name:'Approve summary',exact:true}).click();await expect(page.getByLabel('How did you resolve the flagged items?',{exact:true})).toBeFocused();
    await expect(page.getByLabel('How did you resolve the flagged items?',{exact:true})).toHaveAttribute('aria-invalid','true');await expect(review(page).getByText('Review needs attention',{exact:true})).toHaveCount(0);
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');await page.getByLabel('How did you resolve the flagged items?',{exact:true}).fill('Reviewed source; no tasks selected.');await reviewDialog(page).getByRole('button',{name:'Approve summary',exact:true}).click();
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: APPROVE; calls: 1');
    await page.goto(fixture+'?stale');await expect(page.getByRole('alert')).toContainText('This source changed');await openReview(page);await expect(reviewDialog(page).getByRole('button',{name:'Approve summary',exact:true})).toBeDisabled();
  });
  test('save failure retains draft and lost acknowledgements reconcile before approval',async({page})=>{
    await page.goto(fixture+'?update-error');await selectTask(page);await review(page).getByRole('button',{name:'Save draft'}).click();await expect(page.getByRole('alert')).toContainText('Synthetic save failure.');await expect(review(page).getByRole('article',{name:'Selected task 1',exact:true})).toContainText('2026-12-16');
    await page.goto(fixture+'?lost-save');await selectTask(page);await review(page).getByRole('button',{name:'Save draft'}).click();await openReview(page);await expect(review(page).getByRole('button',{name:'Approve summary & 1 task',exact:true})).toBeDisabled();
    await review(page).getByRole('button',{name:'Check saved draft',exact:true}).click();await expect(review(page).getByRole('button',{name:'Approve summary & 1 task',exact:true})).toBeEnabled();await expect(page.getByRole('status',{name:'Fixture saves'})).toHaveText('Saves: 1');
  });
  test('summary edits and decision conflicts keep local review text',async({page})=>{
    await page.goto(fixture+'?decision-conflict');await openReview(page);await reviewDialog(page).getByRole('button',{name:'Edit summary'}).click();await page.getByLabel('Proposed relationship summary').fill('Reviewed summary');
    await reviewDialog(page).getByRole('button',{name:'Save draft'}).click();await page.getByLabel('Approval note (optional)',{exact:true}).fill('Keep my review');await reviewDialog(page).getByRole('button',{name:'Approve summary',exact:true}).click();await expect(page.getByRole('alert')).toContainText('Synthetic version conflict.');await expect(page.getByLabel('Approval note (optional)',{exact:true})).toHaveValue('Keep my review');
  });
  test('close protects unfinished work and session loss stops playback',async({page})=>{
    await page.goto(fixture+'?audio');await expect(page.getByRole('button',{name:'Play recording',exact:true})).toBeEnabled();await page.getByRole('button',{name:'Play recording',exact:true}).click();
    await page.evaluate(()=>window.dispatchEvent(new Event('crm-session-expired')));await expect.poll(()=>page.locator('audio').evaluate(node=>(node as HTMLAudioElement).paused)).toBe(true);
    await review(page).getByRole('button',{name:'Add task manually',exact:true}).click();page.once('dialog',dialog=>dialog.dismiss());await review(page).getByRole('button',{name:'Close proposal review'}).click();await expect(page.getByLabel('Task title',{exact:true})).toBeVisible();
  });
  test('responsive default/editor layouts and accessible controls',async({page})=>{
    mkdirSync('output/playwright/review-workspace',{recursive:true});
    for(const [width,height] of [[320,780],[390,844],[768,1024],[1440,1000]]) {
      await page.setViewportSize({width,height});await page.goto(fixture+'?audio&warnings');await expect(page.getByRole('button',{name:'Play recording',exact:true})).toBeEnabled();
      expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
      const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();expect(result.violations.map(value=>({id:value.id,nodes:value.nodes.map(node=>({target:node.target,reason:node.failureSummary}))}))).toEqual([]);
      await page.screenshot({path:`output/playwright/review-workspace/review-${width}.png`,fullPage:true});
      await review(page).getByRole('button',{name:'Add task manually',exact:true}).click();await expect(page.getByLabel('Task title',{exact:true})).toBeVisible();
      expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth)).toBe(true);
      const editor=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();expect(editor.violations.map(value=>value.id)).toEqual([]);
      await page.screenshot({path:`output/playwright/review-workspace/editor-${width}.png`,fullPage:true});
    }
  });
  test('full page integration hides capture during review and uses the freshly loaded source',async({page})=>{
    await page.goto(fixture+'?audio&workspace&fresh-source');
    await page.getByRole('button',{name:'Review draft',exact:true}).click();
    await expect(review(page)).toBeVisible();
    await expect(page.getByRole('button',{name:'Upload audio',exact:true})).toBeHidden();
    await expect(page.getByRole('region',{name:'Interaction source review',exact:true})).toBeHidden();
    await expect(page.getByRole('alert')).toHaveCount(0);
    await page.getByRole('button',{name:'Close proposal review',exact:true}).click();
    await expect(page.getByRole('button',{name:'Upload audio',exact:true})).toBeVisible();
  });
  test('failed AI still offers read-only original and transcript review',async({page})=>{
    await page.goto(fixture+'?audio&workspace&failed');
    await page.getByRole('button',{name:'Review transcript',exact:true}).click();
    const dialog=page.getByRole('dialog');await expect(dialog).toBeVisible();
    await expect(dialog.locator('.review-transcript-text')).toContainText('[unrecognisable]');
    await expect(dialog.getByRole('button',{name:'Play recording',exact:true})).toBeEnabled();
    await expect(dialog.getByRole('button',{name:/Add task/})).toHaveCount(0);
    expect(await dialog.locator('[contenteditable=true],textarea').count()).toBe(0);
  });
  test('a stale AI source can be requested again or summarized and stops polling',async({page})=>{
    await page.goto(fixture+'?workspace&ai-stale&no-file');
    const card=page.locator('.interaction-source-card');
    await expect(card.getByText('Needs attention',{exact:true})).toBeVisible();
    await expect(card.getByRole('alert')).toContainText('No draft was saved for this source.');
    const filters=page.getByLabel('Filter sources');
    await expect(filters.getByRole('button',{name:/^Needs attention/})).toContainText('1');
    await expect(filters.getByRole('button',{name:/^Processing/})).toContainText('0');
    mkdirSync('output/playwright/interaction-review',{recursive:true});
    await page.screenshot({path:'output/playwright/interaction-review/stale-source.png',fullPage:true});
    const reads=page.getByLabel('Fixture source reads');
    await expect(reads).not.toHaveText('0');
    const before=await reads.textContent();
    await page.waitForTimeout(2600);
    await expect(reads).toHaveText(before!);
    await card.getByRole('button',{name:'Write summary',exact:true}).click();
    await expect(page.getByRole('dialog')).toBeVisible();
    await page.keyboard.press('Escape');
    await card.getByRole('button',{name:'Request again',exact:true}).click();
    await expect(page.getByLabel('Fixture queued draft')).toContainText('"sourceId":"fixture-source"');
  });
  test('an AI source still processing offers neither action and keeps polling',async({page})=>{
    await page.goto(fixture+'?workspace&ai-waiting&no-file');
    const card=page.locator('.interaction-source-card');
    await expect(card.getByText('Processing',{exact:true})).toBeVisible();
    await expect(card.getByRole('button',{name:'Write summary',exact:true})).toHaveCount(0);
    await expect(card.getByRole('button',{name:'Request again',exact:true})).toHaveCount(0);
    await expect(page.getByLabel('Filter sources').getByRole('button',{name:/^Processing/})).toContainText('1');
    const reads=page.getByLabel('Fixture source reads');
    await expect(reads).not.toHaveText('0');
    const before=Number(await reads.textContent());
    await expect.poll(async()=>Number(await reads.textContent()),{timeout:6000}).toBeGreaterThan(before);
  });
  test('nearby audio tasks stay individually accessible and open the mobile task pane',async({page})=>{
    await page.setViewportSize({width:390,height:844});await page.goto(fixture+'?audio&cluster');
    const links=page.locator('.review-transcript-text').getByRole('button',{name:/^Open task:/});await expect(links).toHaveCount(2);
    await links.nth(1).click();await expect(suggestion(page,2)).toBeVisible();await expect(suggestion(page,2)).toHaveClass(/is-focused/);
    await expect(page.locator('.review-transcript-pane')).toBeHidden();
  });
  test('manual selection of a repeated passage retains its chosen occurrence during save',async({page})=>{
    await page.goto(fixture+'?audio&repeated-timed');await page.locator('[data-block="segment-1"]').focus();await page.keyboard.press('Alt+Enter');
    await page.getByRole('button',{name:'Add task from selection',exact:true}).click();await page.getByLabel('Task due date').fill('2026-12-16');await page.getByRole('checkbox').check();await page.getByRole('button',{name:'Add to draft',exact:true}).click();
    const selected=review(page).getByRole('article',{name:'Selected task 1',exact:true});await expect(selected.getByRole('button',{name:'Show source: ~0:08',exact:true})).toBeVisible();
    await page.getByRole('button',{name:'Save draft',exact:true}).click();await expect(selected.getByRole('button',{name:'Show source: ~0:08',exact:true})).toBeVisible();
    await expect(page.locator('[data-block="segment-0"] .transcript-highlight-selected')).toHaveCount(0);
    await expect(page.locator('[data-block="segment-1"] .transcript-highlight-selected')).toHaveCount(1);
  });
  test('scrubbing reveals the passage while paused and resumes following after manual scrolling',async({page})=>{
    mkdirSync('output/playwright/review-workspace',{recursive:true});
    for (const width of [1440,390]) {
      await page.setViewportSize({width,height:900});await page.goto(fixture+'?audio&long');
      const slider=page.getByLabel('Recording position');const text=page.locator('.review-transcript-text');
      await expect(page.getByRole('button',{name:'Play recording',exact:true})).toBeEnabled();
      const inView=async(selector:string)=>text.evaluate((root,selector)=>{
        const block=root.querySelector(selector)!;const outer=root.getBoundingClientRect(),inner=block.getBoundingClientRect();
        return inner.top>=outer.top-1&&inner.bottom<=outer.bottom+1;
      },selector);
      // Real pointer drag of the range control, not a programmatic media update.
      const box=(await slider.boundingBox())!;await page.mouse.move(box.x+4,box.y+box.height/2);await page.mouse.down();await page.mouse.move(box.x+box.width*.85,box.y+box.height/2,{steps:12});await page.mouse.up();
      await expect.poll(()=>text.evaluate(root=>root.scrollTop)).toBeGreaterThan(300);
      await expect.poll(()=>inView('.is-playing')).toBe(true);
      expect(await page.locator('audio').evaluate(node=>(node as HTMLAudioElement).paused)).toBe(true);
      expect((await slider.boundingBox())!.y).toBeCloseTo(box.y,0);
      await page.screenshot({path:`output/playwright/review-workspace/seek-${width}.png`,fullPage:true});
      await slider.press('End');await expect.poll(()=>inView('[data-block="segment-39"]')).toBe(true);
      await slider.press('Home');await expect.poll(()=>inView('[data-block="segment-0"]')).toBe(true);
      await page.getByRole('button',{name:'Play recording',exact:true}).click();
      await text.hover();await page.mouse.wheel(0,500);await expect(page.getByRole('button',{name:'Back to audio',exact:true})).toBeVisible();
      await slider.press('End');await expect(page.getByRole('button',{name:'Back to audio',exact:true})).toHaveCount(0);await expect.poll(()=>inView('[data-block="segment-39"]')).toBe(true);
    }
  });
  test('missing comments use accessible inline validation and clear when corrected',async({page})=>{
    mkdirSync('output/playwright/review-workspace',{recursive:true});
    for (const width of [1440,390]) {
      await page.setViewportSize({width,height:900});await page.goto(fixture+'?warnings&no-tasks');
      if(width<760)await page.getByRole('button',{name:'Tasks · 0 selected',exact:true}).click();
      await openReview(page);await reviewDialog(page).getByRole('button',{name:'Approve summary',exact:true}).click();
      const comments=page.getByLabel('How did you resolve the flagged items?',{exact:true});
      await expect(comments).toBeFocused();await expect(comments).toHaveAttribute('aria-invalid','true');
      await expect(comments).toHaveAccessibleDescription(/Explain what you checked, corrected or excluded \(at least 5 characters\)/);
      await expect(page.locator('.review-comments').getByRole('alert')).toHaveText('Explain what you checked, corrected or excluded (at least 5 characters).');
      await expect(review(page).getByText('Review needs attention',{exact:true})).toHaveCount(0);
      const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();expect(result.violations.map(value=>({id:value.id,nodes:value.nodes.map(node=>({target:node.target,reason:node.failureSummary}))}))).toEqual([]);
      await page.screenshot({path:`output/playwright/review-workspace/comments-error-${width}.png`,fullPage:true});
      await comments.fill('  no  ');await expect(comments).toHaveAttribute('aria-invalid','true');
      await comments.fill('Please confirm the responsible person.');await expect(comments).toHaveAttribute('aria-invalid','false');await expect(page.locator('.review-comments').getByRole('alert')).toHaveCount(0);
      await openReview(page);await reviewDialog(page).getByRole('button',{name:'Approve summary',exact:true}).click();await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: APPROVE; calls: 1');
    }
  });
  test('transcript reads as continuous paragraph text while only the current passage follows audio',async({page})=>{
    await page.goto(fixture+'?audio');const text=page.locator('.review-transcript-text');
    const original="I'll send you a progress update by Monday, December 14th, 2026. [unrecognisable] I'll need to download the payslip from the employee portal. Could I get it to you by Tuesday, December 15th, 2026?";
    expect(await text.textContent()).toBe(original);await expect(text.locator('.review-transcript-flow')).toHaveCount(1);
    await expect(text.getByRole('button',{name:/Seek to/})).toHaveCount(0);
    expect(await text.locator('[data-block]').evaluateAll(nodes=>nodes.every(node=>getComputedStyle(node).display==='inline'))).toBe(true);
    await expect(page.getByRole('button',{name:'Play recording',exact:true})).toBeEnabled();
    await suggestion(page,2).getByRole('button',{name:'Show source: ~0:14',exact:true}).click();await expect(text.locator('.is-playing')).toHaveCount(1);
    await expect(text.locator('[data-block="segment-2"]')).toHaveClass(/is-playing/);expect(await text.textContent()).toBe(original);
    await page.getByRole('button',{name:'Play recording',exact:true}).click();await expect(page.getByRole('button',{name:'Pause recording',exact:true})).toBeVisible();
    await expect(text.locator('[data-block="segment-2"]')).toHaveClass(/is-playing/);
  });
  test('task intervals are coloured inside the seek bar and remain visible after playback',async({page})=>{
    mkdirSync('output/playwright/review-workspace',{recursive:true});
    for (const width of [1440,390]) {
      await page.setViewportSize({width,height:900});await page.goto(fixture+'?audio');
      const slider=page.getByLabel('Recording position');await expect(page.getByRole('button',{name:'Play recording',exact:true})).toBeEnabled();
      await expect(slider).toHaveCSS('background-image',/linear-gradient.*154, 109, 28/);
      expect((await slider.boundingBox())!.height).toBeGreaterThanOrEqual(24);await expect(page.locator('.review-audio-markers')).toHaveCount(0);
      await slider.press('End');await expect(slider).toHaveCSS('background-image',/linear-gradient.*154, 109, 28/);
      expect(await slider.evaluate(node=>getComputedStyle(node).backgroundImage)).toContain('rgb(23, 99, 79)');
      await page.screenshot({path:`output/playwright/review-workspace/coloured-bar-${width}.png`,fullPage:true});
      await expect(page.getByRole('button',{name:'Recording tasks',exact:true})).toHaveCount(0);
      await showTasks(page);await expect(page.locator('.review-task-meta button[aria-label^="Show source: ~"]')).toHaveCount(2);
      await suggestion(page).getByRole('button',{name:'Show source: ~0:00',exact:true}).click();await expect.poll(()=>page.locator('audio').evaluate(node=>(node as HTMLAudioElement).currentTime)).toBeLessThan(1);
    }
  });
});
