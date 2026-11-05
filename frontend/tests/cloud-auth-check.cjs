// Execute the actual token/PKCE module against in-memory browser and HTTP boundaries.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
const { webcrypto } = require('node:crypto');
const source = fs.readFileSync(require('node:path').join(__dirname, '../src/auth/cognito.ts'), 'utf8').replaceAll('import.meta.env', 'testEnv');

async function run() {
  const values = new Map(), requests = [], navigations = [];
  const location = { origin: 'https://crm.example.test', pathname: '/', hash: '#security', search: '', assign: value => navigations.push(new URL(value)) };
  let deferred;
  const context = {
    exports: {}, testEnv: { VITE_AUTH_MODE: 'cognito', VITE_COGNITO_SIGN_IN_UI: 'hosted', VITE_COGNITO_DOMAIN: 'https://synthetic.auth.ap-southeast-1.amazoncognito.com', VITE_COGNITO_CLIENT_ID: 'synthetic-client' },
    location, sessionStorage: { getItem: key => values.get(key) ?? null, setItem: (key,value) => values.set(key,value), removeItem: key => values.delete(key) },
    history: { replaceState: () => { location.search = ''; } }, crypto: webcrypto, URLSearchParams, TextEncoder, btoa,
    AbortSignal, Event, window: { setTimeout: () => 1, clearTimeout() {}, dispatchEvent() {} },
    fetch: async (url, options) => {
      requests.push({ url, ...options });
      if (String(options?.body).includes('grant_type=refresh_token')) return new Promise(resolve => { deferred = resolve; });
      return { ok: true, json: async () => ({ access_token: 'synthetic-access', refresh_token: 'synthetic-refresh', expires_in: 900 }) };
    },
  };
  vm.runInNewContext(ts.transpileModule(source, { compilerOptions: { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.CommonJS } }).outputText, context);
  const api = context.exports;
  await api.login({ returnHash: '#security' });
  const initial = navigations.at(-1);
  assert.equal(initial.pathname, '/oauth2/authorize');
  assert(initial.searchParams.get('scope').includes('aws.cognito.signin.user.admin'));
  assert.equal(initial.searchParams.get('code_challenge_method'), 'S256');
  const firstVerifier = JSON.parse(values.get('crm.cognito.pkce')).verifier;
  location.search = '?code=synthetic-code&state='+initial.searchParams.get('state');
  assert.equal(await api.completeCallback(), '#security');
  assert.equal(api.currentAccessToken(), 'synthetic-access');
  await api.login({ prompt: 'login', returnHash: '#security' });
  assert(requests.some(item => item.url.endsWith('/auth/logout')));
  assert(requests.some(item => item.url.endsWith('/oauth2/revoke')));
  assert.equal(navigations.at(-1).pathname, '/logout');
  assert.equal(api.currentAccessToken(), null);
  assert.equal(api.takeReauthenticationReturn(), '#security');
  assert.equal(api.takeReauthenticationReturn(), null);
  await api.login({ returnHash: '#security' });
  assert.notEqual(JSON.parse(values.get('crm.cognito.pkce')).verifier, firstVerifier);
  const requestCount = requests.length;
  location.search = '?code=synthetic-code&state=forged';
  await assert.rejects(api.completeCallback(), /invalid or expired/);
  assert.equal(requests.length, requestCount);
  values.set('crm.cognito.refresh', 'synthetic-refresh');
  const refreshing = api.refresh();
  api.clearTokens();
  deferred({ ok: true, json: async () => ({ access_token: 'stale-response', refresh_token: 'stale-refresh', expires_in: 900 }) });
  assert.equal(await refreshing, false);
  assert.equal(api.currentAccessToken(), null);
  assert.equal(api.hasRefreshToken(), false);
  console.log('Cloud auth: self-service scope, PKCE, forced fresh sign-in, forged state and stale refresh checks pass.');
}
run().catch(error => { console.error(error); process.exitCode = 1; });
