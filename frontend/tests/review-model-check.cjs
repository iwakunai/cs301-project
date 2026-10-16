const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve } = require('node:path');
const ts = require('typescript');
const compiled = ts.transpileModule(readFileSync(resolve(__dirname, '../src/features/interactions/transcriptModel.ts'), 'utf8'), {
  compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 },
}).outputText;
const loaded = { exports: {} };
new Function('module', 'exports', compiled)(loaded, loaded.exports);
const { transcriptDocument, anchorQuote, selectionAnchor, transcriptGaps, taskExcerpt, clock } = loaded.exports;
let count = 0;
function check(name, run) { run(); count++; console.log(`PASS: ${name}`); }
const segment = (text, startSeconds, endSeconds) => ({ text, startSeconds, endSeconds });
const source = (text, segments = [], durationSeconds = 60) => ({ transcribedText: text, rawContent: 'different original note', transcriptSegments: segments, durationSeconds });

check('canonical transcript survives Unicode, whitespace and unmatched segment text', () => {
  const text = '  First\n\n[unrecognisable]  客户 🦆\nLast.  ';
  const doc = transcriptDocument(source(text, [segment('First', 0, 2), segment('absent', 2, 4), segment('Last.', 10, 12)]));
  assert.equal(doc.blocks.map(block => block.text).join(''), text);
  for (const block of doc.blocks) assert.equal(text.slice(block.offset, block.offset + block.text.length), block.text);
});
check('missing timing and note sources remain untimed and unmodified', () => {
  const doc = transcriptDocument({ rawContent: 'Original note. No recording.' });
  assert.equal(doc.text, 'Original note. No recording.');
  assert.equal(doc.blocks[0].start, undefined);
  assert.deepEqual(transcriptGaps(doc.blocks), []);
});
check('invalid, overlapping and out-of-bounds segment times cannot create seek anchors', () => {
  const doc = transcriptDocument(source('A B C D E F', [segment('A', -1, 2), segment('B', 1, 3), segment('C', 2, 4), segment('D', NaN, 9), segment('E', 4, 4), segment('F', 9, 15)], 10));
  assert.deepEqual(doc.blocks.filter(block => block.start !== undefined).map(block => block.text), ['B']);
  assert.equal(anchorQuote(doc.text, doc.blocks, 'C').start, undefined);
});
check('unique source excerpts span segments and normalize whitespace without editing the source', () => {
  const doc = transcriptDocument(source('Send the\n\nreport tomorrow.', [segment('Send the', 1, 3), segment('report tomorrow.', 7, 9)]));
  const anchor = anchorQuote(doc.text, doc.blocks, 'the report');
  assert.equal(doc.text.slice(anchor.from, anchor.to), 'the\n\nreport');
  assert.equal(anchor.start, 1); assert.equal(anchor.end, 9);
});
check('repeated or unsupported quotes never get a guessed timestamp or highlight', () => {
  const doc = transcriptDocument(source('Call me. Call me.', [segment('Call me.', 0, 2), segment('Call me.', 3, 5)]));
  assert.deepEqual(anchorQuote(doc.text, doc.blocks, 'Call me.'), { status: 'ambiguous' });
  assert.deepEqual(anchorQuote(doc.text, doc.blocks, 'call me.'), { status: 'unmatched' });
  const selected = selectionAnchor(doc.blocks, 9, 17);
  assert.equal(selected.start, 3); assert.equal(selected.from, 9);
});
check('coverage gaps remain separate from transcription failure or invented words', () => {
  const doc = transcriptDocument(source('Before After', [segment('Before', 0, 2), segment('After', 10, 12)]));
  assert.deepEqual(transcriptGaps(doc.blocks), [{ start: 2, end: 10 }]);
  assert.equal(doc.text, 'Before After');
});
check('existing description contract retains human-readable source context', () => {
  assert.equal(taskExcerpt('Agent note\nSource excerpt: Original promise.'), 'Original promise.');
  assert.equal(taskExcerpt('Source excerpt: Original promise.'), 'Original promise.');
  assert.equal(taskExcerpt('Legacy context Source: Original promise.'), 'Original promise.');
  assert.equal(taskExcerpt('A manual task without a source quote.'), '');
});
check('display clock safely handles absent or malformed media duration', () => {
  assert.equal(clock(80), '1:20'); assert.equal(clock(NaN), '0:00'); assert.equal(clock(-5), '0:00');
});
console.log(`${count} review model checks passed`);
