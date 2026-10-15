import { test, expect, type Page, type Route } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { mkdirSync } from 'node:fs';

const fixture = '/tests/fixtures/feedback.html';
const cases: [number, string][] = [[400,'Check the request'],[401,'Your session expired'],[403,'This action is outside your access'],[404,'The record is unavailable'],[409,'This record changed'],[413,'The file is too large'],[415,'This file format is not supported'],[422,'A few details need another look'],[429,'Please wait before trying again'],[500,'The request could not be completed'],[502,'The service could not be reached'],[503,'The service is temporarily unavailable'],[504,'The service response took too long']];

for (const [status, title] of cases) test(`HTTP ${status} retains real detail and offers appropriate recovery`, async ({ page }) => {
  await page.route('**/api/v1/feedback-test', route => route.fulfill({status,json:{detail:{code:`SYNTHETIC_${status}`,message:'Specific server detail remains visible.'}}}));
  await page.goto(fixture);
  await page.getByLabel('Unsaved draft').fill('Retain this draft');
  await page.getByRole('button',{name:'Read request',exact:true}).click();
  await expect(page.getByRole('heading',{name:title,exact:true})).toBeVisible();
  await expect(page.getByText(`HTTP ${status} · SYNTHETIC_${status}`)).toBeVisible();
  await expect(page.getByText('Specific server detail remains visible.')).toBeVisible();
  await expect(page.getByLabel('Unsaved draft')).toHaveValue('Retain this draft');
  if ([401,403,409,413,415,422].includes(status)) await expect(page.getByRole('button',{name:'Try again',exact:true})).toHaveCount(0);
});

test('slow loading changes explanation once; ready content is never delayed', async ({page}) => {
  await page.clock.install();
  await page.goto(fixture);
  await expect(page.locator('.loading-detail')).toHaveCount(0);
  await page.clock.fastForward(8100);
  await expect(page.getByText('This is taking longer than usual.',{exact:false})).toBeVisible();
  await expect(page.getByText('The saved job is still awaiting a result.',{exact:false})).toBeVisible();
  await expect(page.locator('.loading-state .mascot')).toHaveCount(0);
  await expect(page.locator('q, .brand-tip')).toHaveCount(0);
  mkdirSync('output/playwright/scrooge',{recursive:true});
  await page.screenshot({path:'output/playwright/scrooge/component-loading.png',fullPage:true});
  await page.getByRole('button',{name:'Toggle waiting',exact:true}).click();
  await expect(page.getByText('Retrieving authorized records…',{exact:true})).toHaveCount(0);
});

test('only full-page startup loading shows the finite duck animation and login has no quotation', async ({page}) => {
  let pending: Route | undefined;
  await page.emulateMedia({reducedMotion:'no-preference'});
  await page.route('**/api/v1/auth/session', route => { pending = route; });
  await page.goto('/');
  const loading = page.locator('.loading-state-full-page');
  await expect(loading.getByRole('status')).toContainText('Opening your secure workspace');
  await expect(loading.locator('.mascot img')).toHaveAttribute('src','/scrooge/money-5.webp');
  await expect(page.locator('q, .brand-tip')).toHaveCount(0);
  mkdirSync('output/playwright/scrooge',{recursive:true});
  await page.screenshot({path:'output/playwright/scrooge/full-page-loading.png',fullPage:true});
  expect(pending).toBeDefined();
  await pending!.fulfill({status:401,json:{detail:{message:'No session.'}}});
  await expect(page.getByRole('heading',{name:'Sign in to your workspace'})).toBeVisible();
  await expect(page.locator('.loading-state')).toHaveCount(0);
  await expect(page.locator('q, .brand-tip, .quote-speaker')).toHaveCount(0);
});

test('network failure on a save is uncertain and never auto-retried', async ({page}) => {
  let posts=0;
  await page.route('**/api/v1/feedback-test',route=>{if(route.request().method()==='POST')posts++;return route.abort();});
  await page.goto(fixture);await page.getByRole('button',{name:'Save request',exact:true}).click();
  await expect(page.getByRole('heading',{name:'The outcome is not confirmed'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Try again',exact:true})).toHaveCount(0);
  await expect(page.getByLabel('Unsaved draft')).toHaveValue('Review before approving');
  expect(posts).toBe(1);
});

test('actual 15-second read timeout has actionable recovery', async ({page}) => {
  await page.route('**/api/v1/feedback-test',()=>{});
  await page.goto(fixture);await page.getByRole('button',{name:'Read request',exact:true}).click();
  await expect(page.getByRole('heading',{name:'The request took too long'})).toBeVisible({timeout:22000});
  await expect(page.getByText('The request exceeded its 15-second time limit.',{exact:false})).toBeVisible();
});

test('an unreadable success response never confirms or retries a save', async ({page}) => {
  let count=0;
  await page.route('**/api/v1/feedback-test',route=>{count++;return route.fulfill({status:200,contentType:'application/json',body:'{incomplete'});});
  await page.goto(fixture);await page.getByRole('button',{name:'Save request',exact:true}).click();
  await expect(page.getByRole('heading',{name:'The outcome is not confirmed'})).toBeVisible();
  await expect(page.getByRole('button',{name:'Try again',exact:true})).toHaveCount(0);expect(count).toBe(1);
});

test('Retry-After disables a read retry until the requested delay', async ({page}) => {
  await page.clock.install();
  await page.route('**/api/v1/feedback-test',route=>route.fulfill({status:429,headers:{'Retry-After':'3'},json:{detail:{code:'RATE_LIMIT',message:'Slow down.'}}}));
  await page.goto(fixture);await page.getByRole('button',{name:'Read request',exact:true}).click();
  const retry=page.getByRole('button',{name:'Try again',exact:true});await expect(retry).toBeDisabled();
  await page.clock.fastForward(3100);await expect(retry).toBeEnabled();
});

test('render failure retains the save-uncertainty warning and credits', async ({page}) => {
  await page.goto(fixture);await page.getByRole('button',{name:'Trigger render failure'}).click();
  await expect(page.getByRole('heading',{name:'This view could not be displayed'})).toBeVisible();
  await expect(page.getByText('If a save was in progress, check the record before submitting it again.',{exact:false})).toBeVisible();
  await expect(page.getByRole('link',{name:'Icons8',exact:true})).toBeVisible();
});

async function session(page:Page, role='AGENT') {
  await page.route('**/api/v1/**',route=> {
    if(new URL(route.request().url()).pathname.endsWith('/auth/session')) return route.fulfill({json:{user:{id:'synthetic-staff',name:'Synthetic Reviewer',role,status:'ACTIVE',email:'review@example.invalid'},expiresAt:Date.now()+3600000}});
    return route.fulfill({json:{items:[],total:0,page:1,pageSize:8,hasMore:false}});
  });
}

test('real application handles an unknown page, role denial and directory recovery',async({page})=>{
  await session(page);
  await page.goto('/#not-a-real-page');await expect(page.getByRole('heading',{name:'Page not found'})).toBeVisible();
  await page.goto('/#audit');await expect(page.getByRole('heading',{name:'This page is outside your role'})).toBeVisible();
  await page.route('**/api/v1/clients?**',route=>route.fulfill({status:503,json:{detail:{code:'SERVICE_UNAVAILABLE',message:'Directory temporarily unavailable.'}}}));
  await page.goto('/#clients');await expect(page.getByRole('heading',{name:'The service is temporarily unavailable'})).toBeVisible();
  await expect(page.locator('.workspace-footer .asset-attribution')).toHaveCount(1);
  await expect(page.locator('.sidebar-footer .asset-attribution')).toHaveCount(0);
  await page.unroute('**/api/v1/clients?**');await page.getByRole('button',{name:'Try again',exact:true}).click();
  await expect(page.locator('.request-error')).toHaveCount(0);
});

test('startup service failure can retry without pretending to be signed out',async({page})=>{
  await page.route('**/api/v1/auth/session',route=>route.fulfill({status:503,json:{detail:{message:'Authentication service unavailable.'}}}));
  await page.goto('/');await expect(page.getByRole('heading',{name:'The service is temporarily unavailable'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Sign in to your workspace'})).toHaveCount(0);
  await page.unroute('**/api/v1/auth/session');await page.route('**/api/v1/auth/session',route=>route.fulfill({status:401,json:{detail:{message:'No session.'}}}));
  await page.getByRole('button',{name:'Try again',exact:true}).click();await expect(page.getByRole('heading',{name:'Sign in to your workspace'})).toBeVisible();
});

test('theme fits mobile and desktop, has readable credits and passes scoped axe checks',async({page})=>{
  mkdirSync('output/playwright/scrooge',{recursive:true});
  await session(page);await page.emulateMedia({reducedMotion:'reduce'});
  for(const [width,height] of [[320,780],[390,844],[768,1024],[1440,900]]) {
    await page.setViewportSize({width,height});await page.goto('/#not-a-real-page');
    await expect(page.getByRole('heading',{name:'Page not found'})).toBeVisible();
    expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
    const result=await new AxeBuilder({page}).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();
    expect(result.violations.map(v=>v.id)).toEqual([]);
    await page.screenshot({path:`output/playwright/scrooge/not-found-${width}.png`,fullPage:true});
  }
  await page.getByText('About & credits',{exact:true}).click();await expect(page.getByText('Scrooge McDuck character artwork:',{exact:false})).toBeVisible();
});
