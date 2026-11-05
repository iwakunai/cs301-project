// Execute the actual token manager against isolated browser/HTTP boundaries.
const fs = require('node:fs');
const vm = require('node:vm');
const ts = require('typescript');
const assert = require('node:assert/strict');
const { webcrypto } = require('node:crypto');
const source = fs.readFileSync(require('node:path').join(__dirname,'../src/auth/cognito.ts'),'utf8').replaceAll('import.meta.env','testEnv');
function client(overrides = {}) {
  const values = new Map(), requests = [], navigations = [], events = [];
  let finish, fail = false;
  const location = { origin: 'https://crm.example.test', pathname: '/', search: '', hash: '#security', assign: url => navigations.push(new URL(url)) };
  const context = { exports: {}, testEnv: { VITE_AUTH_MODE:'cognito', VITE_COGNITO_CLIENT_ID:'syntheticclient', VITE_COGNITO_DOMAIN:'https://synthetic.auth.ap-southeast-1.amazoncognito.com', ...overrides },
    location, sessionStorage: { getItem:k=>values.get(k)??null, setItem:(k,v)=>values.set(k,v), removeItem:k=>values.delete(k) },
    crypto:webcrypto, URLSearchParams, TextEncoder, btoa, AbortSignal, Event,
    window:{setTimeout:()=>1,clearTimeout(){},dispatchEvent:event=>events.push(event.type)},
    fetch:async(url,options)=> {
      requests.push({url,...options});
      if (options?.headers?.['X-Amz-Target']?.endsWith('InitiateAuth')) return new Promise(resolve=>{finish=()=>resolve({ok:!fail,json:async()=>fail?{}:{AuthenticationResult:{AccessToken:'refreshed-access',ExpiresIn:900}}});});
      return {ok:true,json:async()=>({})};
    },
  };
  vm.runInNewContext(ts.transpileModule(source,{compilerOptions:{target:ts.ScriptTarget.ES2022,module:ts.ModuleKind.CommonJS}}).outputText,context);
  return {api:context.exports,values,requests,navigations,events,finish:()=>finish(),fail:()=>{fail=true;}};
}
async function run() {
  const c=client();
  assert.equal(c.api.customSignInMode,true);
  await c.api.login({returnHash:'#security'});
  assert.equal(c.navigations.at(-1).href,'https://crm.example.test/#login');
  assert.equal(c.requests.length,0);
  assert.equal(c.api.takeReauthenticationReturn(),'#security');
  c.api.acceptCustomTokens({access_token:'initial-access',refresh_token:'synthetic-refresh',expires_in:900});
  assert.equal(c.api.currentAccessToken(),'initial-access');
  assert.deepEqual([...c.values.keys()],['crm.cognito.refresh']);
  const refreshing=c.api.refresh();
  assert.equal(c.api.refresh(),refreshing,'simultaneous callers share one refresh');
  assert.equal(c.requests.length,1);
  assert.deepEqual(JSON.parse(c.requests[0].body),{ClientId:'syntheticclient',AuthFlow:'REFRESH_TOKEN_AUTH',AuthParameters:{REFRESH_TOKEN:'synthetic-refresh'}});
  c.finish(); assert.equal(await refreshing,true); assert.equal(c.api.currentAccessToken(),'refreshed-access');
  await c.api.login({prompt:'login',returnHash:'#security'});
  assert(c.requests.some(r=>r.url.endsWith('/auth/logout')&&r.headers.Authorization==='Bearer refreshed-access'));
  assert(c.requests.some(r=>r.headers?.['X-Amz-Target']?.endsWith('RevokeToken')));
  assert.equal(c.api.currentAccessToken(),null); assert.equal(c.api.hasRefreshToken(),false);
  assert.equal(c.navigations.at(-1).pathname,'/logout','old hosted cookie is also ended');
  assert.equal(c.api.takeReauthenticationReturn(),'#security');
  const race=client(); race.api.acceptCustomTokens({access_token:'before-logout',refresh_token:'synthetic-refresh',expires_in:900});
  const late=race.api.refresh(); race.api.clearTokens(); race.finish();
  assert.equal(await late,false); assert.equal(race.api.currentAccessToken(),null); assert.equal(race.api.hasRefreshToken(),false);
  const rejected=client(); rejected.api.acceptCustomTokens({access_token:'old',refresh_token:'synthetic-refresh',expires_in:900});
  rejected.fail(); const pending=rejected.api.refresh(); rejected.finish();
  assert.equal(await pending,false); assert.equal(rejected.api.hasRefreshToken(),false); assert.deepEqual(rejected.events,['crm-session-expired']);
  const replacement=client(); replacement.api.acceptCustomTokens({access_token:'old',refresh_token:'old-refresh',expires_in:900});
  replacement.fail(); const oldRefresh=replacement.api.refresh();
  replacement.api.acceptCustomTokens({access_token:'new-session',refresh_token:'new-refresh',expires_in:900}); replacement.finish();
  assert.equal(await oldRefresh,false); assert.equal(replacement.api.currentAccessToken(),'new-session');
  assert.equal(replacement.values.get('crm.cognito.refresh'),'new-refresh'); assert.deepEqual(replacement.events,[]);
  const assessment=client({VITE_ASSESSMENT_ENABLED:'1',VITE_ASSESSMENT_CLIENT_ID:'assessmentclient'});
  assessment.api.acceptCustomTokens({access_token:'assessment-access',refresh_token:'assessment-refresh',expires_in:900},'assessment');
  const assessmentRefresh=assessment.api.refresh();
  assert.equal(JSON.parse(assessment.requests.at(-1).body).ClientId,'assessmentclient');
  assessment.finish();assert.equal(await assessmentRefresh,true);
  await assessment.api.logout();
  assert.equal(JSON.parse(assessment.requests.at(-1).body).ClientId,'assessmentclient');
  assert.equal(assessment.navigations.at(-1).hash,'#login');
  assert.equal(assessment.values.has('crm.cognito.provider'),false);
  console.log('Custom tokens: same-origin sign-in, memory-only access, tab refresh, deduplication, fresh reauthentication, revocation, stale-response and failed-refresh checks pass.');
}
run().catch(error=>{console.error(error);process.exitCode=1;});
