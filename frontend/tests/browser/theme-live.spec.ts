import { test, expect } from '@playwright/test';
import { createHmac } from 'node:crypto';
import { mkdirSync } from 'node:fs';

// Existing public synthetic fixture; this suite never creates or changes CRM records.
function fixtureCode() {
  const alphabet='ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits=[...'JBSWY3DPEHPK3PXP'].map(c=>alphabet.indexOf(c).toString(2).padStart(5,'0')).join('');
  const key=Buffer.from(bits.match(/.{8}/g)!.map(b=>parseInt(b,2)));
  const counter=Buffer.alloc(8);counter.writeBigUInt64BE(BigInt(Math.floor(Date.now()/30000)));
  const hash=createHmac('sha1',key).update(counter).digest();
  return String((hash.readUInt32BE(hash.at(-1)!&15)&0x7fffffff)%1000000).padStart(6,'0');
}

test('Docker production theme signs in and reads real authorized routes without business mutations',async({page})=>{
  test.skip(process.env.LIVE_THEME_CHECK!=='1','Explicit local synthetic Docker smoke only.');
  const errors:string[]=[];page.on('pageerror',error=>errors.push(error.message));
  await page.goto('/');await page.getByLabel('Staff email').fill('sarah.jenkins@staff.scroogebank.internal');
  await page.getByLabel('Password',{exact:true}).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();
  for(let attempt=0;attempt<3;attempt++) {
    await page.getByLabel('Authenticator code').fill(fixtureCode());
    const response=page.waitForResponse(r=>r.url().endsWith('/auth/login/verify')&&r.request().method()==='POST');
    await page.getByRole('button',{name:'Verify and sign in'}).click();const result=await response;
    if(result.ok())break;
    expect([401,429]).toContain(result.status());
    if(attempt<2)await page.waitForTimeout(result.status()===429?61000:30050-Date.now()%30000);
  }
  await expect(page.locator('#workspace-main')).toBeVisible();
  const session=await page.request.get('/api/v1/auth/session');
  expect(session.status()).toBe(200);
  expect((await session.json()).capabilities.demoTools).toBe(false);
  await page.goto('/#clients');await expect(page.getByRole('heading',{name:'My clients',exact:true})).toBeVisible();
  await expect(page.locator('.data-table [aria-busy=true]')).toHaveCount(0);
  await expect(page.locator('.request-error')).toHaveCount(0);
  mkdirSync('output/playwright/scrooge-live',{recursive:true});
  await page.screenshot({path:'output/playwright/scrooge-live/directory-desktop.png',fullPage:true});
  const clients=await page.request.get('/api/v1/clients?page=1&pageSize=20');
  expect(clients.ok()).toBe(true);
  const first=(await clients.json()).items[0];expect(first).toBeTruthy();
  expect(first).not.toHaveProperty('assignedAgentId');
  const profile=await page.request.get(`/api/v1/clients/${first.id}`);
  expect(profile.ok()).toBe(true);expect(await profile.json()).not.toHaveProperty('assignedAgentId');
  await page.goto(`/#client/${first.id}/overview`);
  await expect(page.getByRole('heading',{name:'Client profile',exact:true})).toBeVisible();
  await expect(page.getByText('About this section',{exact:true})).toHaveCount(0);
  await expect(page.getByText('Client record lifecycle',{exact:true})).toHaveCount(0);
  await page.goto(`/#client/${first.id}/interactions`);
  await expect(page.getByRole('button',{name:'Write a note',exact:true})).toBeVisible();
  await expect(page.getByText('Demo tools',{exact:true})).toHaveCount(0);
  await expect(page.getByRole('heading',{name:'Interactions & AI',exact:true})).toHaveCount(0);
  await page.goto('/#not-a-real-page');await expect(page.getByRole('heading',{name:'Page not found'})).toBeVisible();
  await page.setViewportSize({width:390,height:844});await page.screenshot({path:'output/playwright/scrooge-live/not-found-mobile.png',fullPage:true});
  expect(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1)).toBe(true);
  await page.getByText('About & credits',{exact:true}).click();await expect(page.getByText('Scrooge McDuck character artwork:',{exact:false})).toBeVisible();
  expect(errors).toEqual([]);
});
