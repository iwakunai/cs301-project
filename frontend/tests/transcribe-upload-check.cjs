// Execute the actual upload client against synthetic HTTP/XHR boundaries.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
const { webcrypto, createHash } = require('node:crypto');
const path = require('node:path');

const registration = { evidenceId: 'synthetic', jobId: 'job', uploadMode: 'S3_PRESIGNED', completionUrl: '/api/v1/uploads/synthetic/complete',
  directUploadUrl: 'https://crm-audio.s3.ap-southeast-1.amazonaws.com/synthetic', expiresInSeconds: 300,
  requiredHeaders: { 'Content-Type': 'audio/wav', 'If-None-Match': '*', 'x-amz-checksum-sha256': 'synthetic-checksum' } };
const receipt = { id: 'synthetic', uploadStatus: 'UPLOADED', uploadedAt: '2026-11-05T00:00:00Z' };
const absent = { status: 404, body: { detail: { code: 'ORIGINAL_UNAVAILABLE' } } };

function load(replies, put = { status: 200 }, cognitoMode = true) {
  const requests = [], transfers = [];
  class XHR {
    headers = {}; upload = {};
    open(method, url) { this.method = method; this.url = url; }
    setRequestHeader(key, value) { this.headers[key] = value; }
    getResponseHeader() { return 'exact-version'; }
    send(file) {
      transfers.push(this);
      this.status = put.status;
      this.responseText = put.body === undefined ? '' : JSON.stringify(put.body);
      queueMicrotask(() => put.network ? this.onerror() : this.onload());
    }
  }
  const context = { exports: {}, require: () => ({ cognitoMode, currentAccessToken: () => 'synthetic-token', refresh: async () => false }),
    testEnv: {}, XMLHttpRequest: XHR, URL, AbortSignal, Event, DOMException,
    location: { href: 'https://crm.example.test/', origin: 'https://crm.example.test', hash: '#client/synthetic' },
    document: { cookie: 'csrf_token=synthetic-csrf' }, window: { dispatchEvent() {} },
    fetch: async (url, options) => {
      requests.push({ url, ...options });
      const reply = replies.shift();
      assert(reply, 'Unexpected extra HTTP request');
      if (reply.network) throw new TypeError('synthetic disconnected response');
      return { status: reply.status, ok: reply.status >= 200 && reply.status < 300, headers: { get: () => null }, json: async () => reply.body };
    } };
  const source = fs.readFileSync(path.join(__dirname, '../src/api/httpClient.ts'), 'utf8').replaceAll('import.meta.env', 'testEnv');
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText, context);
  return { api: context.exports.httpApiClient, requests, transfers };
}

async function run() {
  const file = new File(['synthetic'], 'meeting.wav', { type: 'audio/wav' });
  let client = load([absent, { status: 200, body: receipt }]);
  assert.equal((await client.api.uploadFile(registration, file)).id, 'synthetic');
  assert.equal(client.transfers.length, 1);
  assert.equal(client.transfers[0].withCredentials, false);
  assert(!('Authorization' in client.transfers[0].headers));
  assert(!('X-CSRF-Token' in client.transfers[0].headers));
  assert.equal(client.transfers[0].headers['If-None-Match'], '*');
  assert(client.requests.every(request => request.headers.Authorization === 'Bearer synthetic-token'));
  assert.equal(JSON.parse(client.requests[1].body).versionId, 'exact-version');

  client = load([{ status: 200, body: receipt }]);
  await client.api.uploadFile(registration, file);
  assert.equal(client.transfers.length, 0, 'Already accepted originals must not be uploaded again');
  for (const put of [{ network: true }, { status: 412 }]) {
    client = load([absent, { status: 200, body: receipt }], put);
    assert.equal((await client.api.uploadFile(registration, file)).id, 'synthetic');
    assert.equal(client.transfers.length, 1);
  }
  client = load([absent, { network: true }]);
  await assert.rejects(client.api.uploadFile(registration, file), error => error.code === 'UPLOAD_NETWORK' && error.outcomeUnknown);
  client = load([{ status: 403, body: { detail: { code: 'FORBIDDEN_OWNERSHIP' } } }]);
  await assert.rejects(client.api.uploadFile(registration, file), error => error.code === 'FORBIDDEN_OWNERSHIP');
  assert.equal(client.transfers.length, 0);
  client = load([], { status: 200, body: receipt }, false);
  await client.api.uploadFile({ ...registration, uploadMode: undefined, directUploadUrl: '/api/v1/uploads/synthetic?token=synthetic' }, file);
  assert.equal(client.transfers[0].withCredentials, true);
  assert.equal(client.transfers[0].headers['X-CSRF-Token'], 'synthetic-csrf');

  const context = { exports: {}, crypto: webcrypto, Uint8Array, require: () => ({ DIRECT_FILE_LIMIT: 20 * 1024 * 1024 }) };
  const source = fs.readFileSync(path.join(__dirname, '../src/components/files/audioChecksum.ts'), 'utf8');
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText, context);
  assert.equal(await context.exports.audioChecksum(new File(['abc'], 'synthetic.wav')), createHash('sha256').update('abc').digest('hex'));
  console.log('Transcribe uploads: checksums, private S3 PUT, exact-version completion, reconciliation, uncertainty, owner denial and local compatibility pass.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
