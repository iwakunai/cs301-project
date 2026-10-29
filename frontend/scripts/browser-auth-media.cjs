// Exercises actual local HTTP authentication, single-use Mailpit recovery and browser microphone capture.
// Uses a disposable synthetic staff member; no seeded passwords are changed.
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const fs = require('node:fs');
const path = require('node:path');
const crypto = require('node:crypto');
const assert = require('node:assert/strict');
function totp(secret = 'JBSWY3DPEHPK3PXP') {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'; let bits = '';
  for (const c of secret) bits += alphabet.indexOf(c).toString(2).padStart(5, '0');
  const key = Buffer.from(bits.match(/.{8}/g).map(byte => parseInt(byte, 2)));
  const counter = Buffer.alloc(8); counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30000)));
  const digest = crypto.createHmac('sha1', key).update(counter).digest();
  return String((digest.readUInt32BE(digest.at(-1) & 15) & 0x7fffffff) % 1000000).padStart(6, '0');
}
(async () => {
  const output = path.join(__dirname, '../qa');
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_EXECUTABLE || 'C:/Program Files/Google/Chrome/Application/chrome.exe', args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream']});
  const context = await browser.newContext({viewport: {width: 1440, height: 1000}});
  const page = await context.newPage(); const errors = [];
  page.on('pageerror', error => errors.push(error.message));
  await page.goto('http://localhost:3000');
  await page.getByLabel('Staff email').fill('marcus.lee@staff.scroogebank.internal');
  await page.getByLabel('Password', {exact: true}).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();
  await page.getByLabel('Authenticator code').fill(totp());
  await page.getByRole('button', {name: 'Verify and sign in'}).click();
  await page.getByRole('heading', {name: 'Relationship Manager Workforce'}).waitFor();
  const email = `browser-ui-qa-${Date.now()}@staff.scroogebank.internal`;
  const name = 'Synthetic UI QA Agent';
  await page.getByRole('button', {name: 'Provision RM Agent'}).click();
  await page.getByLabel('Full Legal Name').fill(name);
  await page.getByLabel('Corporate Staff Email').fill(email);
  await page.getByRole('button', {name: 'Provision User', exact: true}).click();
  const row = page.getByRole('row').filter({hasText: email});
  await row.waitFor();
  await row.getByRole('button', {name: 'Edit name'}).click();
  await page.getByRole('dialog').getByLabel('Staff name', {exact: true}).fill('Synthetic UI QA Reviewed');
  await page.getByRole('button', {name: 'Save name', exact: true}).click();
  await row.getByText('Synthetic UI QA Reviewed', {exact: true}).waitFor();
  await page.screenshot({path: path.join(output, '12-Staff-Name-Edit.png'), fullPage: true});
  // New staff must enroll a unique factor before password recovery is available.
  const enrollmentContext = await browser.newContext();
  const enrollment = await enrollmentContext.newPage();
  await enrollment.goto('http://localhost:3000');
  await enrollment.getByLabel('Staff email').fill(email);
  await enrollment.getByLabel('Password', {exact: true}).fill('LocalOnly!301');
  await enrollment.getByRole('button', {name: 'Continue', exact: true}).click();
  await enrollment.getByRole('button', {name: 'Set up authenticator', exact: true}).click();
  const enrollmentSecret = await enrollment.getByLabel('Manual setup key').inputValue();
  await enrollment.getByLabel('Authenticator code', {exact: true}).fill(totp(enrollmentSecret));
  await enrollment.getByRole('button', {name: 'Verify and enable authenticator'}).click();
  await enrollment.getByRole('checkbox', {name: 'I have saved my recovery codes securely'}).check();
  await enrollment.getByRole('button', {name: 'Continue', exact: true}).click();
  await enrollmentContext.close();
  await row.getByRole('button', {name: 'Reset Pwd'}).click();
  let message;
  for (let attempts = 0; attempts < 60; attempts++) {
    const response = await context.request.get('http://localhost:8025/api/v1/messages');
    const messages = (await response.json()).messages;
    const found = messages.find(message => message.To?.some(recipient => recipient.Address === email));
    if (found) { message = await (await context.request.get(`http://localhost:8025/api/v1/message/${found.ID}`)).json(); break; }
    await page.waitForTimeout(500);
  }
  assert.ok(message, 'The actual worker did not deliver recovery to Mailpit');
  const token = (message.Text || '').match(/#reset-password\/([A-Za-z0-9_-]+)/)?.[1];
  assert.ok(token, 'The actual recovery email did not contain a token');
  const resetContext = await browser.newContext({viewport: {width: 1440, height: 1000}});
  const reset = await resetContext.newPage(); reset.on('pageerror', error => errors.push(error.message));
  await reset.goto(`http://localhost:3000/#reset-password/${token}`);
  await reset.getByRole('heading', {name: 'Set a new password'}).waitFor();
  await reset.screenshot({path: path.join(output, '13-Password-Recovery.png'), fullPage: true});
  await reset.getByLabel('New password', {exact: true}).fill('Synthetic-Recovery-Passphrase-301');
  await reset.getByLabel('Confirm password', {exact: true}).fill('Synthetic-Recovery-Passphrase-301');
  // Enrollment consumes the accepted time step and adjacent replay window.
  await reset.waitForTimeout(60_050 - Date.now() % 30_000);
  await reset.getByLabel('Authenticator code', {exact: true}).fill(totp(enrollmentSecret));
  await reset.getByRole('button', {name: 'Update password', exact: true}).click();
  await reset.getByRole('heading', {name: 'Your password is updated'}).waitFor();
  assert.equal(new URL(reset.url()).hash, '#reset-password');
  await reset.screenshot({path: path.join(output, '14-Password-Recovery-Complete.png'), fullPage: true});
  const replay = await resetContext.request.post('http://localhost:3000/api/v1/auth/reset-password', {data: {token, password: 'Synthetic-Recovery-Passphrase-301', totp: totp(enrollmentSecret)}});
  assert.equal(replay.status(), 400, 'Used recovery token was not rejected');
  await reset.getByRole('button', {name: 'Return to sign in'}).click();
  await reset.getByRole('heading', {name: 'Sign in to your workspace'}).waitFor();
  await row.getByRole('button', {name: 'Deactivate', exact: true}).click();
  await page.getByLabel('Mandatory Justification / Departure Reason').fill('Disposable synthetic browser QA account completed.');
  await page.getByRole('button', {name: 'Confirm Deactivation', exact: true}).click();
  await row.getByText('DISABLED', {exact: true}).waitFor();
  await reset.goto('http://localhost:3000');
  await reset.getByLabel('Staff email').fill('weiming.tan@staff.scroogebank.internal');
  await reset.getByLabel('Password', {exact: true}).fill('LocalOnly!301');await reset.getByRole('button', {name: 'Continue', exact: true}).click();
  await reset.getByLabel('Authenticator code').fill(totp());
  await reset.getByRole('button', {name: 'Verify and sign in'}).click();
  await reset.getByRole('heading', {name: 'Your relationship workspace'}).waitFor();
  await reset.goto('http://localhost:3000/#client/CL-2026-0042/interactions');
  await reset.getByRole('button', {name: 'Register Audio', exact: true}).click();
  await reset.getByRole('button', {name: 'Start recording', exact: true}).click();
  await reset.getByText('Microphone recording is active', {exact: true}).waitFor();
  await reset.waitForTimeout(1400);
  await reset.getByRole('button', {name: 'Stop recording', exact: true}).click();
  await reset.getByText('Ready to upload:', {exact: false}).waitFor();
  await reset.screenshot({path: path.join(output, '15-Microphone-Recording.png'), fullPage: true});
  assert.equal(await reset.locator('audio').count(), 1);
  await reset.getByRole('dialog').getByRole('button', {name: 'Cancel', exact: true}).click();
  assert.deepEqual(errors, []);
  await browser.close();
  fs.writeFileSync(path.join(output, 'Browser-Auth-Media-Receipt.json'), JSON.stringify({checkedAt: new Date().toISOString(), passed: true, pageErrors: errors, scope: ['real Admin login', 'synthetic staff provision', 'versioned staff name edit', 'actual worker Mailpit recovery', 'password reset HTTP and used-token rejection', 'synthetic staff disabled', 'fake-device actual MediaRecorder bytes and local preview', 'recording cancellation'], limitations: ['microphone fake browser device; no real person recorded', 'recorded preview cancelled rather than uploaded; offline inference tested separately', 'no cloud authentication claim']}, null, 2));
  console.log('Actual staff edit, Mailpit password reset and browser microphone capture passed.');
})().catch(error => { console.error(error); process.exitCode = 1; });
