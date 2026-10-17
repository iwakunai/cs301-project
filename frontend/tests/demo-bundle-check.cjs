// Run against a normal release build: npm run build, then this check.
const fs = require('node:fs');
const path = require('node:path');
const assert = require('node:assert/strict');
const assets = path.join(__dirname, '../dist/assets');
const scripts = fs.readdirSync(assets).filter(name => name.endsWith('.js'));
assert(scripts.length > 0, 'Build the normal release artifact first');
for (const name of scripts) {
  const text = fs.readFileSync(path.join(assets, name), 'utf8');
  for (const marker of ['Open client chat simulator', 'Receive synthetic message', 'Simulate a synthetic inbound message', 'mock-whatsapp/send']) {
    assert(!text.includes(marker), `${name} contains demo simulator implementation: ${marker}`);
  }
}
console.log('Normal release artifact excludes demo simulator implementation.');
