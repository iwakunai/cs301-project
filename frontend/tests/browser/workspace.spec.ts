import { test, expect, type Page } from '@playwright/test';
import AxeBuilder from '@axe-core/playwright';
import { createHmac } from 'node:crypto';
import { mkdirSync, writeFileSync } from 'node:fs';
import { join } from 'node:path';

// These are the already-published synthetic local fixtures, never real staff secrets.
const baseline = process.env.BASELINE_MODE === '1';
const output = join('output/playwright', baseline ? 'baseline' : 'redesign');
mkdirSync(output, { recursive: true });
const sizes = [[1920,1080],[1440,900],[1280,800],[768,1024],[390,844]];
function code() {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits = [...'JBSWY3DPEHPK3PXP'].map(character => alphabet.indexOf(character).toString(2).padStart(5,'0')).join('');
  const key = Buffer.from(bits.match(/.{8}/g)!.map(byte => parseInt(byte,2)));
  const counter = Buffer.alloc(8); counter.writeBigUInt64BE(BigInt(Math.floor(Date.now()/30000)));
  const hash = createHmac('sha1',key).update(counter).digest();
  return String((hash.readUInt32BE(hash.at(-1)! & 15) & 0x7fffffff) % 1000000).padStart(6,'0');
}
async function signIn(page: Page, email: string) {
  await page.goto('/');
  await page.getByLabel('Staff email').fill(email);
  await page.getByLabel('Password',{ exact:true }).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();
  for (let attempt=0;attempt<4;attempt++) {
    await page.getByLabel('Authenticator code').fill(code());
    const response = page.waitForResponse(response => response.url().endsWith('/auth/login/verify') && response.request().method()==='POST');
    await page.getByRole('button',{name:'Verify and sign in'}).click();
    const result=await response;
    if (result.ok()) break;
    expect([401,429]).toContain(result.status());
    // Repeated QA sessions respect one-use TOTP and the unchanged login throttle.
    if (attempt<3) await page.waitForTimeout(result.status()===429 ? 61_000 : 30_050-Date.now()%30_000);
  }
  await expect(page.locator('#workspace-main')).toBeVisible();
}
async function route(page: Page, hash: string) {
  await page.goto('/#'+hash);
  await expect(page.locator('#workspace-main')).toBeVisible();
  await expect(page.locator('[aria-busy=true]')).toHaveCount(0);
  await page.waitForTimeout(300);
}
async function capture(page: Page, name: string) {
  await page.screenshot({ path:join(output,name+'.png'), fullPage:true });
  const width = await page.evaluate(() => ({ viewport:innerWidth, page:document.documentElement.scrollWidth }));
  if (!baseline) expect(width.page, name+' page overflow').toBeLessThanOrEqual(width.viewport+1);
}
async function accessibility(page: Page, name: string) {
  if (baseline) return;
  const result = await new AxeBuilder({ page }).withTags(['wcag2a','wcag2aa','wcag21aa','wcag22aa']).analyze();
  writeFileSync(join(output,name+'-accessibility.json'),JSON.stringify(result.violations,null,2));
  expect.soft(result.violations.map(v => ({ id:v.id, impact:v.impact, nodes:v.nodes.map(n => n.target) })),name+' accessibility').toEqual([]);
}

test('staff sign-in, responsive branding and reduced motion', async ({ page }) => {
  const errors: string[] = []; page.on('pageerror',error => errors.push(error.message));
  for (const [width,height] of sizes) { await page.setViewportSize({width,height}); await page.goto('/'); await expect(page.getByRole('heading',{name:'Sign in to your workspace'})).toBeVisible(); await capture(page,`login-${width}`); }
  if (!baseline) {
    await accessibility(page,'login');
    await expect(page.getByRole('link',{name:'Icons8',exact:true})).toBeVisible();
    const icon = page.locator('img[src="/scrooge/icon.svg"]');
    await expect(icon).toHaveCount(1);
    expect(await icon.evaluate((image: HTMLImageElement) => image.complete && image.naturalWidth>0)).toBe(true);
    await page.getByRole('button',{name:'Show password'}).click(); await expect(page.getByLabel('Password',{exact:true})).toHaveAttribute('type','text');
    await page.emulateMedia({reducedMotion:'reduce'});
    await page.getByRole('button',{name:'Pause decorative motion'}).click();
    await expect(page.locator('[data-motion=paused]')).toHaveCount(1);
  }
  expect(errors).toEqual([]);
});

test('Agent has usable client sections at five sizes and real search, forms and task lifecycle', async ({page}) => {
  const errors: string[]=[]; page.on('pageerror',error => errors.push(error.message));
  await signIn(page,'sarah.jenkins@staff.scroogebank.internal');
  for (const [width,height] of sizes) {
    await page.setViewportSize({width,height});
    for (const [name,hash] of [['dashboard','dashboard'],['clients','clients'],['overview','client/CL-2026-0204/overview'],['accounts','client/CL-2026-0204/accounts'],['transactions','client/CL-2026-0204/transactions'],['interactions','client/CL-2026-0204/interactions'],['evidence','client/CL-2026-0204/evidence'],['kyc','client/CL-2026-0204/kyc'],['tasks','client/CL-2026-0204/tasks'],['imports','import-runs']]) {
      await route(page,hash); await capture(page,`${name}-${width}`);
      if (width===1440) await accessibility(page,name);
    }
  }
  if (baseline) return;
  await page.setViewportSize({width:1440,height:900}); await route(page,'clients');
  await page.getByLabel('Find a client',{exact:true}).fill('Amelia');
  await expect(page.locator('#client-finder-results').getByText('Tan, Amelia',{exact:true}).first()).toBeVisible();
  await page.locator('#client-finder-results button').first().focus(); await page.keyboard.press('Escape'); await expect(page.locator('#client-finder-results')).toHaveCount(0);
  const hash = new URL(page.url()).hash; await page.getByRole('link',{name:'Skip to main content'}).focus(); await page.keyboard.press('Enter'); expect(new URL(page.url()).hash).toBe(hash); await expect(page.locator('#workspace-main')).toBeFocused();
  await page.getByRole('button',{name:'Add client',exact:true}).click(); const dialog=page.getByRole('dialog');
  await expect(dialog).toBeVisible(); await accessibility(page,'create-dialog');
  await dialog.getByLabel(/First Name/).fill('Changed');
  page.once('dialog', confirmation => confirmation.dismiss()); await page.keyboard.press('Escape'); await expect(dialog).toBeVisible();
  page.once('dialog', confirmation => confirmation.dismiss()); await dialog.getByRole('button',{name:'Cancel',exact:true}).click(); await expect(dialog).toBeVisible();
  await dialog.getByLabel(/First Name/).fill(''); await page.keyboard.press('Escape'); await expect(dialog).toHaveCount(0);
  await expect(page.getByRole('button',{name:'Add client',exact:true})).toBeFocused();
  await page.getByRole('button',{name:'Add client',exact:true}).click();
  const stamp=Date.now();
  await dialog.getByLabel('First Name (2–50 alphabetic)').fill('Srikar'); await dialog.getByLabel('Last Name (2–50 alphabetic)').fill('Demo');
  await dialog.getByLabel('Date of Birth').fill('1990-04-15'); await dialog.getByLabel('Email address').fill(`srikar.${stamp}@synthetic.example`);
  await dialog.getByLabel('Mobile Number (10–15 digits)').fill('+65'+String(stamp).slice(-8)); await dialog.getByLabel('Residential Address (5–100 characters)').fill('10 Synthetic Avenue'); await dialog.getByLabel('Postal Code (4–10)').fill('018888');
  await dialog.getByLabel('State / region').fill('Singapore');
  await dialog.getByRole('button',{name:'Save & Open Client 360'}).click(); await expect(dialog).toHaveCount(0);
  const clientId=new URL(page.url()).hash.split('/')[1]; expect(clientId).toBeTruthy();
  await capture(page,'created-client');
  await page.getByRole('button',{name:'Verify identity',exact:true}).click(); await page.getByLabel('Verification Notes & Evidence Reference (Mandatory)').fill('Reviewed synthetic identity originals during isolated QA.'); await page.getByRole('button',{name:'Confirm Verification'}).click(); await expect(page.getByRole('dialog')).toHaveCount(0);
  await route(page,`client/${clientId}/accounts`); await page.getByRole('button',{name:'Open account',exact:true}).click(); await page.getByRole('dialog').getByRole('button',{name:'Open account',exact:true}).click(); await expect(page.getByRole('dialog')).toHaveCount(0); await capture(page,'created-account');
  await route(page,`client/${clientId}/tasks`); await page.getByRole('button',{name:/Create task/i}).click(); const taskDialog=page.getByRole('dialog');
  await taskDialog.getByLabel('Task title').fill('Synthetic QA follow-up'); await taskDialog.getByLabel('Task description').fill('Call the fictional client after reviewing the current original.'); await taskDialog.getByLabel('Due date').fill('2026-12-15');
  await taskDialog.getByRole('button',{name:/Save|Create/}).click(); await expect(taskDialog).toHaveCount(0); await expect(page.getByText('Synthetic QA follow-up',{exact:true})).toBeVisible(); await capture(page,'saved-task');
  await route(page,'client/CL-2026-0206/transactions'); await expect(page.getByRole('heading',{name:'No linked accounts'})).toBeVisible();
  await route(page,'audit'); await expect(page.getByRole('heading',{name:'This page is outside your role'})).toBeVisible();
  expect(errors).toEqual([]);
});

test('Operations Admin has operational views and no private client sections', async ({page}) => {
  await signIn(page,'marcus.lee@staff.scroogebank.internal');
  for (const [name,hash] of [['staff','staff'],['audit','audit'],['imports','import-runs'],['admin-profile','client/CL-2026-0204/overview']]) { await route(page,hash); await capture(page,'admin-'+name); await accessibility(page,'admin-'+name); }
  await route(page,'client/CL-2026-0204/accounts'); await expect(page.getByRole('heading',{name:'This page is outside your role'})).toBeVisible();
  for (const endpoint of ['/clients/CL-2026-0204/accounts','/clients/CL-2026-0204/onboarding','/clients/CL-2026-0204/kyc']) expect((await page.request.get('/api/v1'+endpoint)).status()).toBe(403);
  await page.setViewportSize({width:390,height:844}); await route(page,'staff'); await capture(page,'admin-staff-mobile');
});

test('Root retains staff-only navigation and no client portfolio', async ({page}) => {
  await signIn(page,'jane.root@staff.scroogebank.internal'); await capture(page,'root-staff'); await accessibility(page,'root-staff');
  await route(page,'clients'); await expect(page.getByRole('heading',{name:'This page is outside your role'})).toBeVisible(); expect((await page.request.get('/api/v1/clients')).status()).toBe(403);
  await route(page,'audit'); await expect(page.getByRole('heading',{name:'Audit log'})).toBeVisible(); expect((await page.request.get('/api/v1/audit-events')).status()).toBe(200); await capture(page,'root-audit');
  await route(page,'staff'); await page.setViewportSize({width:390,height:844}); await capture(page,'root-staff-mobile');
});
