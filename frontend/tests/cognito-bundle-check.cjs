// Run against a Cognito release build (scripts/release-spa.sh runs it). Fails if a published local
// fixture credential or local-only credential/recovery UI reaches the cloud bundle.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const dist = path.join(__dirname, '../dist');
const files = [];
(function walk(dir) { for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
  const full = path.join(dir, entry.name);
  if (entry.isDirectory()) walk(full); else if (/\.(js|html|css|map|json)$/.test(entry.name)) files.push(full);
} })(dist);
assert(files.some(f => f.endsWith('.js')), 'Build the release artifact first');
const text = files.map(f => fs.readFileSync(f, 'utf8')).join('\n');
for (const marker of ['LocalOnly!301', 'JBSWY3DPEHPK3PXP']) {
  assert(!text.includes(marker), `bundle contains a published local fixture value: ${marker}`);
}
if (process.argv.includes('--cognito')) {
  // Local UI strings (the authApi route table itself is shared and harmless).
  for (const marker of ['scroogebank.internal', 'Authenticator or recovery code', 'DEMO ENVIRONMENT · USE SYNTHETIC DATA ONLY']) {
    assert(!text.includes(marker), `Cognito bundle still contains local sign-in UI: ${marker}`);
  }
  assert(text.includes('/oauth2/authorize'), 'Cognito bundle is missing the managed-login flow');
  if (process.env.VITE_COGNITO_SIGN_IN_UI !== 'hosted') {
    assert(text.includes('USER_SRP_AUTH'), 'Custom sign-in must include the SRP authentication flow');
    assert(text.includes('Staff sign-in is not configured'), 'Custom sign-in must fail closed on missing configuration');
  }
}
console.log('Bundle excludes local fixture credentials' + (process.argv.includes('--cognito') ? ' and local-only authentication paths.' : '.'));
