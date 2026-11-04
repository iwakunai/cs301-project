// Run against a Cognito release build (scripts/release-spa.sh runs it). Fails if a published local
// fixture credential, the local password/MFA form or a hard-coded API origin reaches the bundle.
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
  for (const marker of ['scroogebank.internal', 'Enter your email and password to start again', 'Authenticator or recovery code', 'Set up authenticator']) {
    assert(!text.includes(marker), `Cognito bundle still contains local sign-in UI: ${marker}`);
  }
  assert(text.includes('/oauth2/authorize'), 'Cognito bundle is missing the managed-login flow');
}
console.log('Bundle excludes local fixture credentials' + (process.argv.includes('--cognito') ? ' and local sign-in UI.' : '.'));
