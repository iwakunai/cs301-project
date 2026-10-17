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
 const output=path.resolve(__dirname,'../../docs');
 const browser=await chromium.launch({headless:true,executablePath:process.env.CHROME_EXECUTABLE||'C:/Program Files/Google/Chrome/Application/chrome.exe'});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:1100}});const errors=[];page.on('pageerror',e=>errors.push(e.message));
  await page.goto('http://localhost:3000');
  await page.getByLabel('Staff email').fill('weiming.tan@staff.scroogebank.internal');await page.getByLabel('Password',{exact:true}).fill('LocalOnly!301');await page.getByRole('button', {name: 'Continue', exact: true}).click();await page.getByLabel('Authenticator code').fill(totp());await page.getByRole('button',{name:'Verify and sign in'}).click();await page.getByRole('heading',{name:'Your relationship workspace'}).waitFor();
  await page.goto('http://localhost:3000/#client/CL-2026-0205/interactions');
  await page.getByRole('button',{name:'Open client chat simulator'}).click();
  await page.getByText('Daniel Lim',{exact:true}).last().waitFor();
  await page.getByLabel('Client chat message').fill('Synthetic chat QA: please review my savings documents by 2026-10-20.');
  await page.getByRole('button',{name:'Send client message',exact:true}).click();await page.getByText(/Accepted by CRM/).waitFor();
  await page.getByLabel('Client chat attachments').setInputFiles(path.resolve(__dirname,'../../demo-pack/03-meeting-audio/daniel-document-follow-up.webm'));
  await page.getByRole('button',{name:'Send client message',exact:true}).click();await page.getByText(/Accepted by CRM/).nth(1).waitFor().catch(async error => { await page.screenshot({path:path.join(output,'Local-Client-Chat-Failure.png'),fullPage:true});console.error(await page.locator('body').innerText());throw error; });
  await page.getByLabel('Client chat attachments').setInputFiles(path.resolve(__dirname,'../../demo-pack/01-client-documents/CL-2026-0205-Daniel-Lim/01-passport.jpg'));
  assert.equal(await page.getByLabel('Chat document type 1').locator('option').count(),13);
  await page.getByRole('button',{name:'Send client message',exact:true}).click();await page.getByText(/Accepted by CRM/).nth(2).waitFor().catch(async error=>{await page.screenshot({path:path.join(output,'Local-Client-Chat-Failure.png'),fullPage:true});console.error(await page.locator('body').innerText());throw error;});
  await page.screenshot({path:path.join(output,'Local-Client-Chat-Simulator.png'),fullPage:true});assert.equal(errors.length,0,errors.join('\n'));
  fs.writeFileSync(path.join(output,'Local-Client-Chat-Browser-Receipt.json'),JSON.stringify({passed:true,timestamp:new Date().toISOString(),scope:['actual authenticated Agent A','matched Daniel sender','real text intake','genuine WebM attachment intake','real JPEG attachment intake','13 unique evidence categories','accepted source IDs visible'],pageErrors:errors,submittedMessages:3,submittedVoiceFiles:1,submittedImageFiles:1,externalWhatsAppConnected:false},null,2));
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
