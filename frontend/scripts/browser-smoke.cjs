// Native-browser acceptance check. Run with PLAYWRIGHT_MODULE set if Playwright is not installed locally.
// Synthetic fixtures only; no cloud calls or stored browser profiles.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
function totp() {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'; let bits = '';
  for (const character of 'JBSWY3DPEHPK3PXP') bits += alphabet.indexOf(character).toString(2).padStart(5, '0');
  const key = Buffer.from(bits.match(/.{8}/g).map(byte => parseInt(byte, 2)));
  const counter = Buffer.alloc(8); counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const digest = crypto.createHmac('sha1', key).update(counter).digest(); const offset = digest.at(-1) & 15;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1000000).padStart(6, '0');
}
(async () => {
  const output = path.join(__dirname, '..', 'qa'); fs.mkdirSync(output, {recursive: true});
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_EXECUTABLE || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  const context = await browser.newContext({viewport: {width: 1440,height: 1000}});
  const page = await context.newPage(); const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto(process.env.FRONTEND_URL || 'http://localhost:3000');
  await page.getByRole('heading', {name:'Sign in to your workspace'}).waitFor();
  await page.screenshot({path: path.join(output,'01-Login.png'),fullPage:true});
  if (process.env.LOGIN_ONLY) { await browser.close(); console.log('Login page rendered.'); return; }
  await page.getByLabel('Staff email').fill('weiming.tan@staff.scroogebank.internal');
  await page.getByLabel('Password',{exact:true}).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();
  await page.getByLabel('Authenticator code').fill(totp());
  await page.getByRole('button',{name:'Verify and sign in'}).click();
  await page.getByRole('heading',{name:'Your relationship workspace'}).waitFor();
  await page.getByText('Opening your secure workspace').waitFor({state:'hidden'});
  await page.getByText('Retrieving authorized records...', {exact:true}).waitFor({state:'hidden'});
  await page.screenshot({path: path.join(output,'02-Dashboard.png'),fullPage:true});
  await page.getByRole('button',{name:'My Clients',exact:true}).click();
  await page.getByRole('heading',{name:/My Clients|Client Directory|Client Portfolio|Assigned Client/i}).waitFor();
  await page.getByText('Retrieving authorized records...', {exact:true}).waitFor({state:'hidden'});
  await page.screenshot({path:path.join(output,'03-Clients.png'),fullPage:true});
  assert.equal(errors.length,0,errors.join('\n'));
  await page.setViewportSize({width:390,height:844});
  await page.screenshot({path:path.join(output,'04-Mobile.png'),fullPage:true});
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  assert.equal(overflow,false,'The mobile viewport overflowed horizontally');
  await browser.close(); fs.writeFileSync(path.join(output,'Browser-Smoke-Receipt.json'),JSON.stringify({checkedAt:new Date().toISOString(),pageErrors:errors,mobileOverflow:overflow,scope:['real login','dashboard','clients','mobile layout']},null,2));
  console.log('Real login/dashboard/clients/mobile browser smoke passed.');
})().catch(error => { console.error(error); process.exitCode=1; });
