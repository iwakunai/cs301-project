const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const crypto = require('node:crypto');
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
function totp() {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  const bits = [...'JBSWY3DPEHPK3PXP'].map(c => alphabet.indexOf(c).toString(2).padStart(5, '0')).join('');
  const key = Buffer.from(bits.match(/.{8}/g).map(byte => parseInt(byte, 2)));
  const counter = Buffer.alloc(8); counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const digest = crypto.createHmac('sha1', key).update(counter).digest(); const offset = digest.at(-1) & 15;
  return String((digest.readUInt32BE(offset) & 0x7fffffff) % 1000000).padStart(6, '0');
}
(async () => {
  const output = path.resolve(__dirname, '../../docs');
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_EXECUTABLE || 'C:/Program Files/Google/Chrome/Application/chrome.exe'});
  try {
    const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
    const errors = []; page.on('pageerror', error => errors.push(error.message));
    await page.goto('http://localhost:3000');
    await page.getByLabel('Staff email').fill('sarah.jenkins@staff.scroogebank.internal');
    await page.getByLabel('Password', {exact: true}).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();
    await page.getByLabel('Authenticator code').fill(totp());
    await page.getByRole('button', {name: 'Verify and sign in'}).click();
    await page.getByRole('heading', {name: 'Your relationship workspace'}).waitFor();
    await page.goto('http://localhost:3000/#client/CL-2026-0204/evidence');
    await page.getByRole('button', {name: 'Register Document', exact: true}).click();
    await page.getByRole('option', {name: 'Payslip', exact: true}).waitFor({state: 'attached'});
    await page.getByRole('option', {name: 'Source of Wealth Declaration', exact: true}).waitFor({state: 'attached'});
    await page.getByRole('combobox').selectOption('PAYSLIP');
    await page.screenshot({path: path.join(output, 'Demo-Evidence-Categories.png'), fullPage: true});
    assert.equal(errors.length, 0, errors.join('\n'));
    // No uploads or decisions are submitted by this visual check.
    fs.writeFileSync(path.join(output, 'Demo-Browser-Receipt.json'), JSON.stringify({passed: true,
      timestamp: new Date().toISOString(), scope: ['real login', 'demo client evidence page',
      'supporting document categories visible'], submittedUploads: 0, pageErrors: errors}, null, 2));
  } finally { await browser.close(); }
})().catch(error => {console.error(error); process.exitCode = 1;});
