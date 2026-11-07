import { test, expect, type Page } from '@playwright/test';
import { mkdirSync } from 'node:fs';
import AxeBuilder from '@axe-core/playwright';

const fixture = '/tests/fixtures/dated-followups.html';
const review = (page: Page) => page.getByRole('region', { name: 'AI proposal review', exact: true });
const list = (page: Page) => page.getByLabel('Review task list', { exact: true });
const panel = (page: Page) => page.getByRole('dialog', { name: 'Review summary and tasks', exact: true });
async function showTasks(page: Page) {
  const tab = page.getByRole('navigation', { name: 'Review panes' }).getByRole('button', { name: /^Tasks/ });
  if (await tab.isVisible()) await tab.click();
}
async function openReview(page: Page) {
  await review(page).getByRole('button', { name: 'Review & approve', exact: true }).click();
  await expect(panel(page)).toBeVisible();
}

test.describe('cleanup review workspace', () => {
  test('source markup remains literal text without executable elements', async ({ page }) => {
    let dialogs = 0;
    page.on('dialog', async dialog => { dialogs++; await dialog.dismiss(); });
    await page.goto(fixture + '?literal-markup&no-tasks');
    await expect(review(page)).toContainText('<img src=x onerror=alert(1)> Please review the document.');
    await expect(review(page).locator('img')).toHaveCount(0);
    expect(dialogs).toBe(0);
  });

  test('summary-only retry retains selected tasks and requires no approval', async ({page}) => {
    await page.goto(fixture+'?summary-unavailable&typed-task-issue&retry-summary');
    await openReview(page);
    await expect(panel(page)).toContainText('1 task selected');
    await panel(page).getByRole('textbox',{name:'Approval note (optional)',exact:true}).fill('Retain my approval note during retry.');
    await panel(page).getByRole('button',{name:'Retry summary',exact:true}).click();
    await expect(panel(page)).toContainText('A progress update and a payslip were discussed.');
    await expect(panel(page)).toContainText('1 task selected');
    await expect(panel(page).getByRole('textbox',{name:'Approval note (optional)',exact:true})).toHaveValue('Retain my approval note during retry.');
    await expect(page.getByRole('status',{name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
  });
  test('unsaved task changes block summary retry until saved', async ({page}) => {
    await page.goto(fixture+'?summary-unavailable&retry-summary');
    await showTasks(page);
    await list(page).locator('.review-task-expand').first().click();
    await list(page).getByRole('button',{name:'Dismiss',exact:true}).first().click();
    await openReview(page);
    await expect(panel(page).getByRole('button',{name:'Retry summary',exact:true})).toBeDisabled();
    await expect(panel(page)).toContainText('Save your task changes before retrying the summary.');
    await panel(page).getByRole('button',{name:'Save draft',exact:true}).click();
    await expect(panel(page).getByRole('button',{name:'Retry summary',exact:true})).toBeEnabled();
  });
  test('review has two main actions and no decision-mode selector', async ({ page }) => {
    await page.goto(fixture + '?no-tasks');
    await openReview(page);
    const actions = panel(page).locator('.review-decisions').getByRole('button');
    await expect(actions).toHaveText(['Save draft', 'Approve summary']);
    await expect(panel(page).getByRole('button', { name: 'Approve', exact: true })).toHaveCount(0);
    await expect(panel(page).getByRole('button', { name: 'Needs clarification', exact: true })).toHaveCount(0);
    await expect(panel(page).getByRole('button', { name: 'Reject draft', exact: true })).toHaveCount(0);
    await expect(review(page).locator('.review-header-actions').getByRole('button', {name:'Save draft',exact:true})).toHaveCount(0);
    await expect(panel(page).getByLabel('Approval note (optional)', {exact:true})).toHaveAccessibleDescription('Recorded when you approve.');
    await expect(page.getByRole('status', {name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
  });

  test('rejection is confirmed separately, works without a summary and returns focus on cancellation', async ({ page }) => {
    await page.goto(fixture + '?summary-unavailable&typed-issues&no-tasks');
    await openReview(page);
    await panel(page).getByLabel('Approval note (optional)', {exact:true}).fill('Keep my source review notes.');
    await panel(page).getByText('More actions', {exact:true}).click();
    await panel(page).getByRole('button', {name:'Reject draft…',exact:true}).click();
    const confirm = page.getByRole('dialog', {name:'Reject draft?',exact:true});
    await expect(confirm.getByText('No approved summary or tasks will be created. The original source is retained.', {exact:true})).toBeVisible();
    await expect(confirm.getByRole('button', {name:'Back to review',exact:true})).toBeFocused();
    await expect(page.getByRole('status', {name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
    await page.keyboard.press('Escape');
    await expect(panel(page).getByText('More actions', {exact:true})).toBeFocused();
    await expect(panel(page).getByLabel('Approval note (optional)', {exact:true})).toHaveValue('Keep my source review notes.');
    await panel(page).getByText('More actions', {exact:true}).click();
    await panel(page).getByRole('button', {name:'Reject draft…',exact:true}).click();
    await confirm.getByLabel('Rejection reason (optional)', {exact:true}).fill('The draft cannot be supported by the source.');
    await confirm.getByRole('button', {name:'Reject draft',exact:true}).click();
    await expect(page.getByRole('status', {name:'Fixture decision'})).toHaveText('Decision: REJECT; calls: 1');
    await expect(page.getByRole('status', {name:'Fixture saves'})).toHaveText('Saves: 0');
  });

  test('unsaved changes block rejection; saving a draft never records a decision', async ({ page }) => {
    await page.goto(fixture + '?no-tasks');
    await openReview(page);
    await panel(page).getByRole('button', {name:'Edit summary',exact:true}).click();
    await panel(page).getByLabel('Proposed relationship summary').fill('The discussion and its next steps need further source review.');
    await panel(page).getByText('More actions', {exact:true}).click();
    await expect(panel(page).getByRole('button', {name:'Reject draft…',exact:true})).toBeDisabled();
    await expect(panel(page).getByText('Save your changes before rejecting this draft.', {exact:true})).toBeVisible();
    await expect(panel(page).getByRole('button', {name:'Approve summary',exact:true})).toBeDisabled();
    await panel(page).getByRole('button', {name:'Save draft',exact:true}).click();
    await expect(page.getByRole('status', {name:'Fixture saves'})).toHaveText('Saves: 1');
    await expect(page.getByRole('status', {name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
    await expect(panel(page).getByRole('button', {name:'Reject draft…',exact:true})).toBeEnabled();
    await panel(page).getByText('More actions', {exact:true}).focus();
    await page.keyboard.press('Escape');
    await expect(panel(page)).toBeVisible();
    await expect(panel(page).locator('.review-more-actions')).not.toHaveAttribute('open', '');
  });

  test('existing clarification records remain reviewable without a clarification action', async ({ page }) => {
    await page.goto(fixture + '?clarified&no-tasks');
    await openReview(page);
    await expect(panel(page).getByRole('button', {name:'Needs clarification',exact:true})).toHaveCount(0);
    await panel(page).getByRole('button', {name:'Approve summary',exact:true}).click();
    await expect(page.getByRole('status', {name:'Fixture decision'})).toHaveText('Decision: APPROVE; calls: 1');
  });

  test('normal and rejection panels fit desktop and phone with accessible controls', async ({ page }) => {
    for (const [width,height] of [[1440,900],[390,844]]) {
      await page.setViewportSize({width,height});
      await page.goto(fixture + '?selected30&typed-issues');
      await openReview(page);
      for (const rejection of [false,true]) {
        if (rejection) {
          await panel(page).getByText('More actions', {exact:true}).click();
          await panel(page).getByRole('button', {name:'Reject draft…',exact:true}).click();
        }
        const dialog = page.getByRole('dialog');
        expect(await dialog.evaluate(node => node.scrollWidth <= node.clientWidth + 1)).toBe(true);
        const actions = dialog.locator('.review-decisions');
        await actions.scrollIntoViewIfNeeded();
        await expect(actions).toBeVisible();
        const result = await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();
        expect(result.violations.map(value => ({id:value.id,targets:value.nodes.map(node=>node.target)}))).toEqual([]);
      }
    }
  });

  test('compact rows expand separately, search dates and preserve selected total across filters', async ({ page }) => {
    await page.goto(fixture + '?audio&selected30');
    const selected = list(page).getByRole('article', { name: /^Selected task/ });
    await expect(selected).toHaveCount(30);
    await expect(list(page).locator('.review-task-expand[aria-expanded=true]')).toHaveCount(0);
    const firstTitle = (await selected.first().locator('strong').innerText()).trim();
    const date = (await selected.first().locator('.review-task-date').innerText()).match(/\d{4}-\d{2}-\d{2}/)![0];
    await selected.first().locator('.review-task-expand').click();
    await expect(selected.first().getByRole('button', { name: 'Edit', exact: true })).toBeVisible();
    await selected.nth(1).locator('.review-task-expand').click();
    await expect(selected.first().getByRole('button', { name: 'Edit', exact: true })).toHaveCount(0);
    await expect(list(page).locator('.review-task-expand[aria-expanded=true]')).toHaveCount(1);
    await review(page).getByRole('button', { name: 'Selected', exact: true }).click();
    await page.getByLabel('Search tasks', { exact: true }).fill(date);
    await expect.poll(() => selected.count()).toBeGreaterThan(0);
    await page.getByLabel('Search tasks', { exact: true }).fill('no matching task exists');
    await expect(list(page).getByRole('article')).toHaveCount(0);
    await expect(list(page)).toContainText('No tasks match.');
    await expect(review(page).getByText(/30\/30 selected/)).toBeVisible();
    await page.getByLabel('Search tasks', { exact: true }).fill('');
    await review(page).getByRole('button', { name: 'Suggested', exact: true }).click();
    await expect(selected).toHaveCount(0);
    await expect(list(page).getByRole('article', { name: /^Suggested task/ })).toHaveCount(0);
    await expect(page.getByRole('status', { name: 'Fixture saves' })).toHaveText('Saves: 0');
  });

  test('removing an earlier row never edits another task and saved payload retains the intended task', async ({ page }) => {
    await page.goto(fixture + '?audio&selected30');
    await review(page).getByRole('button', { name: 'Selected', exact: true }).click();
    const rows = list(page).getByRole('article', { name: /^Selected task/ });
    const removedTitle = (await rows.first().locator('strong').innerText()).trim();
    const retainedTitle = (await rows.nth(1).locator('strong').innerText()).trim();
    const finalTitle = (await rows.last().locator('strong').innerText()).trim();
    await rows.first().locator('.review-task-expand').click();
    await rows.first().getByRole('button', { name: 'Remove', exact: true }).click();
    await expect(rows).toHaveCount(29);
    await expect(rows.first().locator('strong')).toHaveText(retainedTitle);
    await rows.first().locator('.review-task-expand').click();
    await rows.first().getByRole('button', { name: 'Edit', exact: true }).click();
    await expect(page.getByLabel('Task title', { exact: true })).toHaveValue(retainedTitle);
    await page.getByLabel('Task title', { exact: true }).fill('Reviewed retained task');
    await page.getByRole('checkbox', { name: 'I checked the action, responsible person and date.' }).check();
    await page.getByRole('button', { name: 'Update task', exact: true }).click();
    await review(page).getByRole('button', { name: 'Save draft', exact: true }).click();
    const payload = page.getByRole('status', { name: 'Fixture selected drafts' });
    await expect(payload).toContainText('Reviewed retained task');
    await expect(payload).toContainText(finalTitle);
    expect((await payload.innerText()).replace('Selected drafts: ', '').split('; ').map(value => value.slice(12))).not.toContain(removedTitle);
    await expect(page.getByRole('status', { name: 'Fixture decision' })).toHaveText('Decision: none; calls: 0');
  });

  test('source link reveals a filtered-out task without changing the selected payload', async ({ page }) => {
    await page.goto(fixture + '?audio');
    await review(page).getByRole('button', { name: 'Selected', exact: true }).click();
    await page.getByLabel('Search tasks', { exact: true }).fill('hidden source-linked task');
    await expect(list(page).getByRole('article')).toHaveCount(0);
    const link = page.getByRole('button', { name: /^Open task:/ }).first();
    await link.click();
    await expect(page.getByLabel('Search tasks', { exact: true })).toHaveValue('');
    await expect(review(page).getByRole('button', { name: 'All', exact: true })).toHaveAttribute('aria-pressed', 'true');
    await expect(review(page).getByText('Filters cleared to show the linked task.')).toBeVisible();
    await expect(list(page).locator('.review-task-expand[aria-expanded=true]')).toHaveCount(1);
    await expect(list(page).locator('.review-task-expand[aria-expanded=true]')).toBeFocused();
    await expect(page.getByRole('status', { name: 'Fixture selected drafts' })).toHaveText('Selected drafts: none');
  });

  test('supported maximum and 100-row diagnostic keep scrolling and review access bounded across sizes', async ({ page }) => {
    mkdirSync('output/playwright/cleanup-workspace', { recursive: true });
    for (const width of [320, 390, 768, 1440]) {
      for (const mode of ['selected30', 'stress100']) {
        await page.setViewportSize({ width, height: 900 });
        await page.goto(`${fixture}?audio&${mode}`);
        await showTasks(page);
        await expect(list(page).getByRole('article')).toHaveCount(mode === 'stress100' ? 100 : 30);
        await list(page).scrollIntoViewIfNeeded();
        const initial = await page.evaluate(() => ({ page: scrollY, transcript: document.querySelector('.review-transcript-text')!.scrollTop }));
        const dimensions = await list(page).evaluate(root => ({ client: root.clientHeight, content: root.scrollHeight, overflow: getComputedStyle(root).overflowY }));
        expect(dimensions.content).toBeGreaterThan(dimensions.client);
        expect(dimensions.client).toBeGreaterThan(50);
        expect(dimensions.client).toBeLessThan(650);
        expect(dimensions.overflow).toBe('auto');
        await list(page).hover();
        await page.mouse.wheel(0, 100_000);
        await expect.poll(() => list(page).evaluate(root => Math.abs(root.scrollHeight - root.clientHeight - root.scrollTop))).toBeLessThanOrEqual(2);
        expect(await page.evaluate(() => scrollY)).toBe(initial.page);
        expect(await page.locator('.review-transcript-text').evaluate(root => root.scrollTop)).toBe(initial.transcript);
        const last = await list(page).getByRole('article').last().boundingBox();
        const outer = (await list(page).boundingBox())!;
        expect(last!.y + last!.height).toBeLessThanOrEqual(outer.y + outer.height + 1);
        const savedScroll = await list(page).evaluate(root => root.scrollTop);
        await openReview(page);
        await expect(panel(page).getByRole('heading', { name: 'Summary', exact: true })).toBeVisible();
        const final = panel(page).getByRole('button', { name: /^Approve summary/ });
        await final.scrollIntoViewIfNeeded();
        await expect(final).toBeInViewport();
        expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
        await panel(page).getByRole('button', { name: 'Close dialog', exact: true }).click();
        await expect(list(page)).toBeVisible();
        expect(await list(page).evaluate(root => root.scrollTop)).toBeCloseTo(savedScroll, 0);
        if (width === 390) await page.screenshot({ path: `output/playwright/cleanup-workspace/${mode}-${width}.png`, fullPage: true });
      }
    }
  });

  test('unavailable summary blocks approval while task draft edits can still be saved', async ({ page }) => {
    await page.goto(fixture + '?audio&summary-unavailable');
    await openReview(page);
    await expect(panel(page).getByLabel('Proposed relationship summary')).toHaveValue('');
    await expect(panel(page).getByRole('button', { name: 'Approve summary', exact: true })).toBeDisabled();
    await panel(page).getByRole('button', { name: 'Close dialog', exact: true }).click();
    await page.getByRole('button', { name: 'Add task manually', exact: true }).click();
    await page.getByLabel('Task title', { exact: true }).fill('Check source before follow-up');
    await page.getByLabel('Task due date', { exact: true }).fill('2026-12-18');
    await page.getByRole('checkbox').check();
    await page.getByRole('button', { name: 'Add to draft', exact: true }).click();
    await review(page).getByRole('button', { name: 'Save draft', exact: true }).click();
    await expect(page.getByRole('status', { name: 'Fixture selected drafts' })).toContainText('Check source before follow-up');
    await openReview(page);
    await expect(panel(page).getByRole('button', { name: 'Approve summary & 1 task', exact: true })).toBeDisabled();
    await expect(page.getByRole('status', { name: 'Fixture decision' })).toHaveText('Decision: none; calls: 0');
    await panel(page).getByLabel('Proposed relationship summary').fill('Participants discussed an update and supporting documents. Confirm the next steps before arranging follow-up.');
    await panel(page).getByRole('button', { name: 'Save draft', exact: true }).click();
    await expect(panel(page).getByRole('button', { name: 'Approve summary & 1 task', exact: true })).toBeEnabled();
  });

  test('blocking typed issue needs a saved disposition while task guidance does not demand filler notes', async ({ page }) => {
    await page.goto(fixture + '?audio&typed-issues');
    await openReview(page);
    await expect(panel(page).getByLabel(/^Flagged item \d+ resolution$/)).toHaveCount(1);
    await expect(panel(page).getByLabel('Approval note (optional)', { exact: true })).toBeVisible();
    await panel(page).getByRole('button', { name: 'Approve summary', exact: true }).click();
    await expect(panel(page).getByRole('alert')).toContainText('Explain how you resolved or excluded each flagged item');
    await expect(page.getByRole('status', { name: 'Fixture decision' })).toHaveText('Decision: none; calls: 0');
    await panel(page).getByLabel('Flagged item 1 outcome').selectOption('EXCLUDED');
    await panel(page).getByLabel('Flagged item 1 resolution').fill('Excluded unsupported portions after comparing with the original recording.');
    await expect(panel(page).getByRole('button', { name: 'Approve summary', exact: true })).toBeDisabled();
    await panel(page).getByRole('button', { name: 'Save draft', exact: true }).click();
    await expect(page.getByRole('status', { name: 'Fixture resolutions' })).toContainText('coverage-1');
    await expect(page.getByRole('status', { name: 'Fixture resolutions' })).toContainText('EXCLUDED');
    await panel(page).getByRole('button', { name: 'Close dialog', exact: true }).click();
    await openReview(page);
    await expect(panel(page).getByLabel('Flagged item 1 outcome')).toHaveValue('EXCLUDED');
    await expect(panel(page).getByLabel('Flagged item 1 resolution')).toHaveValue('Excluded unsupported portions after comparing with the original recording.');
    await panel(page).getByRole('button', { name: 'Approve summary', exact: true }).click();
    await expect(page.getByRole('status', { name: 'Fixture decision' })).toHaveText('Decision: APPROVE; calls: 1');
  });

  test('task uncertainty follows the saved source excerpt even inside staff-written description', async ({ page }) => {
    await page.goto(fixture + '?audio&typed-task-issue');
    await openReview(page);
    await expect(panel(page).getByText('Confirm who owns the selected action.', { exact: true })).toBeVisible();
    await panel(page).getByRole('button', { name: 'Approve summary & 1 task', exact: true }).click();
    await expect(panel(page).getByRole('alert')).toContainText('Explain how you resolved or excluded each flagged item');
    await expect(page.getByRole('status', { name: 'Fixture decision' })).toHaveText('Decision: none; calls: 0');
    await panel(page).getByRole('button', { name: 'Close dialog', exact: true }).click();
    await list(page).getByRole('article', { name: 'Selected task 1', exact: true }).locator('.review-task-expand').click();
    await list(page).getByRole('button', { name: 'Remove', exact: true }).click();
    await review(page).getByRole('button', { name: 'Save draft', exact: true }).click();
    await openReview(page);
    await expect(panel(page).getByLabel(/^Flagged item \d+ resolution$/)).toHaveCount(0);
    await expect(panel(page).getByLabel('Approval note (optional)', { exact: true })).toBeVisible();
  });

  test('overlapping passage exposes each task with keyboard dismissal and focus return', async ({ page }) => {
    await page.goto(fixture + '?audio&overlap');
    const trigger = page.getByRole('button', { name: 'Open 2 tasks for this passage', exact: true });
    await expect(trigger).toHaveCount(1);
    await trigger.focus();
    await trigger.press('Enter');
    const chooser = page.getByRole('group', { name: 'Tasks for this passage', exact: true });
    await expect(chooser).toBeVisible();
    const choices = chooser.getByRole('button').filter({ hasNotText: 'Close task choices' });
    await expect(choices).toHaveCount(2);
    const secondTitle = (await choices.nth(1).innerText()).trim();
    await page.keyboard.press('Escape');
    await expect(chooser).toHaveCount(0);
    await expect(trigger).toBeFocused();
    await trigger.press('Space');
    await choices.nth(1).focus();
    await choices.nth(1).press('Enter');
    await expect(chooser).toHaveCount(0);
    const expanded = list(page).locator('.review-task-expand[aria-expanded=true]');
    await expect(expanded).toHaveText(secondTitle);
    await expect(expanded).toBeFocused();
  });

  test('delayed frames cannot steal a chosen task after dismissing and reopening the chooser', async ({ page }) => {
    await page.goto(fixture + '?audio&overlap');
    await page.evaluate(() => {
      const request = window.requestAnimationFrame.bind(window);
      const cancel = window.cancelAnimationFrame.bind(window);
      const pending = new Map<number, FrameRequestCallback>();
      let next = 0;
      window.requestAnimationFrame = callback => { pending.set(++next, callback); return next; };
      window.cancelAnimationFrame = id => { pending.delete(id); };
      window.addEventListener('release-review-test-frames', () => {
        window.requestAnimationFrame = request;
        window.cancelAnimationFrame = cancel;
        for (const callback of pending.values()) callback(performance.now());
        pending.clear();
      }, { once: true });
    });
    const trigger = page.getByRole('button', { name: 'Open 2 tasks for this passage', exact: true });
    const chooser = page.getByRole('group', { name: 'Tasks for this passage', exact: true });
    await trigger.press('Enter');
    await expect(chooser).toBeVisible();
    await page.keyboard.press('Escape');
    await expect(chooser).toHaveCount(0);
    await expect(trigger).toBeFocused();
    await trigger.press('Space');
    const second = chooser.getByRole('button', { name: 'Review the progress update', exact: true });
    await second.focus();
    await expect(second).toBeFocused();
    // Release frames only after the user's choice. Delayed initial focus must not replace it.
    await page.evaluate(() => window.dispatchEvent(new Event('release-review-test-frames')));
    await expect(second).toBeFocused();
    mkdirSync('output/playwright', { recursive: true });
    await page.screenshot({ path: 'output/playwright/review-chooser-focus.png' });
    // Use the active element, not locator.press(), which would refocus and hide the race.
    await page.keyboard.press('Enter');
    await expect(chooser).toHaveCount(0);
    const expanded = list(page).locator('.review-task-expand[aria-expanded=true]');
    await expect(expanded).toHaveText('Review the progress update');
    await expect(expanded).toBeFocused();
  });

  test('manual review starts with an empty summary and preserves the source for comparison', async ({ page }) => {
    await page.goto(fixture + '?audio&workspace');
    await page.getByRole('button', { name: 'Write summary', exact: true }).click();
    const dialog = page.getByRole('dialog', { name: 'Write summary', exact: true });
    await expect(dialog.getByRole('textbox', { name: 'Summary', exact: true })).toHaveValue('');
    await expect(dialog.getByRole('button', { name: 'Approve summary', exact: true })).toBeDisabled();
    await dialog.getByText('Compare with the saved source', { exact: true }).click();
    await expect(dialog).toContainText("I'll send you a progress update");
    await dialog.getByRole('textbox', { name: 'Summary', exact: true }).fill('   ');
    await expect(dialog.getByRole('button', { name: 'Approve summary', exact: true })).toBeDisabled();
  });

  test('a new draft is explicitly queued from the saved source without approving anything', async ({ page }) => {
    await page.goto(fixture + '?workspace&audio');
    await page.getByText('Read full source', {exact:true}).click();
    await page.getByRole('button', {name:'Prepare new draft',exact:true}).click();
    await expect(page.getByRole('status', {name:'Fixture queued draft'})).toContainText('"sourceId":"fixture-source","expectedVersion":1,"expectedClientVersion":1');
    await expect(page.getByText('Preparing a source-backed draft', {exact:true})).toBeVisible();
    await expect(page.getByRole('status', {name:'Fixture decision'})).toHaveText('Decision: none; calls: 0');
  });

  test('short-screen reflow keeps the review dialog usable at effective 200 percent desktop width', async ({ page }) => {
    // 720 CSS px is the reflow width of a 1440px desktop at 200% zoom. This
    // checks layout reflow; it is not browser-zoom or screen-reader acceptance.
    await page.setViewportSize({ width: 720, height: 450 });
    await page.goto(fixture + '?audio&selected30');
    await showTasks(page);
    await openReview(page);
    const final = panel(page).getByRole('button', { name: 'Approve summary & 30 tasks', exact: true });
    await final.scrollIntoViewIfNeeded();
    await expect(final).toBeInViewport();
    expect(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth)).toBe(true);
    await page.keyboard.press('Escape');
    await expect(panel(page)).toHaveCount(0);
    await expect(review(page).getByRole('button', { name: 'Review & approve', exact: true })).toBeFocused();
  });
});
