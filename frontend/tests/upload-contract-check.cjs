const assert = require('node:assert/strict');
const { readFileSync } = require('node:fs');
const { resolve, dirname } = require('node:path');
const ts = require('typescript');

// Exercise the production helpers without a DOM, server or generated source copy.
function load(file) {
  const module = { exports: {} };
  const code = ts.transpileModule(readFileSync(file, 'utf8'), { compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 } }).outputText;
  new Function('module', 'exports', 'require', code)(module, module.exports, name => load(resolve(dirname(file), name + '.ts')));
  return module.exports;
}
const rules = load(resolve(__dirname, '../src/components/files/fileRules.ts'));
const { sendRegisteredFile } = load(resolve(__dirname, '../src/components/files/registeredUpload.ts'));
const recording = new File(['synthetic'], 'meeting.wav', { type: 'audio/wav' });
const registration = { evidenceId: 'synthetic-original', jobId: 'synthetic-job', directUploadUrl: '/synthetic-upload', requiredHeaders: {}, expiresInSeconds: 300 };
const notAccepted = () => Promise.reject({ status: 404, code: 'ORIGINAL_UNAVAILABLE' });
let passed = 0;
async function check(name, run) { await run(); passed++; console.log(`PASS: ${name}`); }

(async () => {
  await check('selection rules reject empty, unsupported and oversized files', () => {
    assert.match(rules.selectionError(new File([], 'empty.pdf', { type: 'application/pdf' }), 'documents'), /empty/);
    assert.match(rules.selectionError(new File(['x'], 'word.docx', { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' }), 'documents'), /Word/);
    const oversized = rules.selectionError(new File([new Uint8Array(rules.DIRECT_FILE_LIMIT + 1)], 'large.wav', { type: 'audio/wav' }), 'audio');
    assert.match(oversized, /limit by 1 byte/);
    assert.match(oversized, /20,971,521 bytes selected; maximum 20,971,520 bytes/);
    assert.equal(rules.selectionError(new File([new Uint8Array(rules.DIRECT_FILE_LIMIT)], 'bound.wav', { type: 'audio/wav' }), 'audio'), '');
  });
  await check('browser MIME gaps preserve supported document/audio selection', () => {
    assert.equal(rules.fileMime(new File(['x'], 'original.PDF')), 'application/pdf');
    assert.equal(rules.fileMime(new File(['x'], 'voice.webm', { type: 'video/webm' })), 'audio/webm');
    assert.equal(rules.selectionError(new File(['x'], 'original.tiff'), 'documents'), '');
    assert.notEqual(rules.selectionError(recording, 'documents'), '');
  });
  await check('lost acknowledgement of an accepted original never creates a second registration', async () => {
    let registrations = 0; let transfers = 0;
    const api = { uploadFile: async () => { transfers++; throw { code: 'UPLOAD_NETWORK' }; }, getEvidenceAccessUrl: async () => ({ accessUrl: '/synthetic-accepted' }) };
    await sendRegisteredFile(api, { file: recording }, async () => { registrations++; return registration; }, () => {});
    assert.equal(registrations, 1); assert.equal(transfers, 1);
  });
  await check('unaccepted interrupted transfer retries the same registration', async () => {
    let registrations = 0; let transfers = 0; let patch = {};
    const api = { getEvidenceAccessUrl: notAccepted, uploadFile: async () => { if (++transfers === 1) throw { code: 'UPLOAD_NETWORK' }; } };
    const register = async () => { registrations++; return registration; };
    await assert.rejects(sendRegisteredFile(api, { file: recording }, register, value => Object.assign(patch, value)), error => error.uncertain === true);
    await sendRegisteredFile(api, { file: recording, registration: patch.registration, status: 'uncertain' }, register, () => {});
    assert.equal(registrations, 1); assert.equal(transfers, 2);
  });
  await check('failed acceptance check keeps uncertainty and sends no new bytes', async () => {
    let mutations = 0;
    const api = { getEvidenceAccessUrl: async () => { throw new Error('Connection unavailable'); }, uploadFile: async () => mutations++ };
    await assert.rejects(sendRegisteredFile(api, { file: recording, registration, status: 'uncertain' }, async () => { mutations++; return registration; }, () => {}), error => error.uncertain === true);
    assert.equal(mutations, 0);
  });
  await check('explicit expiry renews an unaccepted capability once', async () => {
    let registrations = 0; let transfers = 0;
    const api = { getEvidenceAccessUrl: notAccepted, uploadFile: async () => { if (++transfers === 1) throw { code: 'UPLOAD_EXPIRED' }; } };
    await sendRegisteredFile(api, { file: recording, registration }, async () => { registrations++; return { ...registration, evidenceId: 'renewed' }; }, () => {});
    assert.equal(registrations, 1); assert.equal(transfers, 2);
  });
  await check('accepted original takes precedence over expiry response', async () => {
    let registrations = 0;
    const api = { getEvidenceAccessUrl: async () => ({}), uploadFile: async () => { throw { code: 'UPLOAD_EXPIRED' }; } };
    await sendRegisteredFile(api, { file: recording, registration }, async () => { registrations++; return registration; }, () => {});
    assert.equal(registrations, 0);
  });
  await check('explicit byte rejection is surfaced without retry or acceptance claims', async () => {
    let probes = 0;
    const api = { getEvidenceAccessUrl: async () => probes++, uploadFile: async () => { throw { status: 422, code: 'INVALID_BYTES' }; } };
    await assert.rejects(sendRegisteredFile(api, { file: recording, registration }, async () => registration, () => {}), error => error.code === 'INVALID_BYTES' && !error.uncertain);
    assert.equal(probes, 0);
  });
  console.log(`${passed} upload/selection contract checks passed`);
})().catch(error => { console.error(error); process.exitCode = 1; });
